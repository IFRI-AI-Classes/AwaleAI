"""FastAPI endpoints with isolated, versioned SQLite game sessions."""
import logging
import os
from pathlib import Path
import time
from typing import Annotated, Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from engine.game import Game
from agents import difficulty
from agents.difficulty import AGENTS
from agents.rng import MAX_SEED, generate_seed, turn_rng
from api.session_store import (
    SQLiteSessionStore, StorageError, SessionNotFound, VersionConflict, SessionCapacity,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# All workers must use the same persistent SQLite file.
SESSION_TTL = 3600
MAX_SESSIONS = 256


def _get_winner_key(game):
    winner = game.get_winner()
    return f"player{winner}" if winner is not None else None


def _game_to_state(game, game_id=None, seed=None):
    s1, s2 = game.final_scores()
    return {
        "game_id": str(game_id) if game_id is not None else None,
        "seed": seed,
        "version": game.plies,
        "board": list(game.board.holes),
        "scores": {"player1": s1, "player2": s2},
        "granaries": {"player1": s1, "player2": s2},
        "current_player": f"player{game.current_player}",
        "game_over": game.is_game_over(),
        "end_reason": game.end_reason(),
        "winner": _get_winner_key(game),
        "valid_moves": game.get_valid_moves(),
    }


PlayerKey = Literal["player1", "player2"]
Seed = Annotated[int, Field(strict=True, ge=0, le=48)]
GameSeed = Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)]


class PlayerConfig(BaseModel):
    name: str = Field(default="Joueur", max_length=80)
    type: Literal["human", "ai"] = "human"
    agent: Optional[Literal["random", "minimax", "alphabeta", "qlearning", "qpairs"]] = None
    depth: Optional[int] = Field(default=None, strict=True)


class StartRequest(BaseModel):
    player1: PlayerConfig
    player2: PlayerConfig
    seed: Optional[GameSeed] = None


class MoveRequest(BaseModel):
    game_id: UUID
    version: int = Field(strict=True, ge=0)
    pit_index: int = Field(strict=True, ge=0, le=11)
    player: PlayerKey


class AIMoveRequest(BaseModel):
    game_id: UUID
    version: int = Field(strict=True, ge=0)
    player: PlayerKey
    agent: str
    depth: Optional[int] = Field(default=None, strict=True)
    board: Optional[list[Seed]] = Field(default=None, min_length=12, max_length=12)


def _check_turn(session, req, player_type):
    game = session.game
    if req.version != game.plies:
        raise HTTPException(status_code=409, detail="Le plateau a changé. Ce coup est périmé.")
    if game.is_game_over():
        raise HTTPException(status_code=400, detail="La partie est terminée.")
    expected = f"player{game.current_player}"
    if req.player != expected:
        raise HTTPException(status_code=400, detail=f"C'est le tour de {expected}.")
    if session.players[req.player]["type"] != player_type:
        raise HTTPException(status_code=400, detail="Le type du joueur ne correspond pas à ce coup.")


@router.post("/api/game/start")
def start_game(req: StartRequest, request: Request):
    key = str(uuid4())
    seed = req.seed if req.seed is not None else generate_seed()
    players = {
        "player1": req.player1.model_dump(),
        "player2": req.player2.model_dump(),
    }
    for player in players.values():
        if player["type"] == "ai" and player["agent"] is not None:
            try:
                player["depth"] = difficulty.effective_depth(player["agent"], player["depth"])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
    session = request.app.state.session_store.create(
        key, Game(), players, SESSION_TTL, MAX_SESSIONS, seed=seed,
    )
    return _game_to_state(session.game, key, session.seed)


@router.get("/api/game/{game_id}")
def get_game(game_id: UUID, request: Request):
    store = request.app.state.session_store
    with store.lock_for(game_id):
        session = store.load(game_id, ttl=SESSION_TTL)
        return _game_to_state(session.game, game_id, session.seed)


@router.post("/api/game/move")
def human_move(req: MoveRequest, request: Request):
    store = request.app.state.session_store
    with store.lock_for(req.game_id):
        session = store.load(req.game_id, ttl=SESSION_TTL)
        _check_turn(session, req, "human")
        if not session.game.play_move(req.pit_index):
            raise HTTPException(status_code=400, detail="Coup invalide.")
        session.moves.append({"version": session.game.plies, "player": req.player, "pit_index": req.pit_index})
        store.save(req.game_id, session, expected_version=req.version, ttl=SESSION_TTL)
        return _game_to_state(session.game, req.game_id, session.seed)


@router.get("/api/agents")
def get_agents():
    return {"agents": AGENTS}


@router.post("/api/game/ai-move")
def ai_move(req: AIMoveRequest, request: Request):
    store = request.app.state.session_store
    with store.lock_for(req.game_id):
        session = store.load(req.game_id, ttl=SESSION_TTL)
        _check_turn(session, req, "ai")
        game = session.game
        if req.board is not None and req.board != game.board.holes:
            raise HTTPException(status_code=409, detail="Le plateau envoyé est périmé.")
        agent = req.agent.lower()
        try:
            depth = difficulty.effective_depth(agent, req.depth)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        rng = turn_rng(session.seed, game.plies) if session.seed is not None else None
        start = time.perf_counter()
        hole, nodes = difficulty.choose_move_by_agent(game, agent, depth, rng=rng)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        if not game.play_move(hole):
            raise HTTPException(status_code=500, detail="L'IA a renvoyé un coup invalide.")
        session.players[req.player].update(agent=agent, depth=depth)
        session.moves.append({"version": game.plies, "player": req.player, "pit_index": hole})
        store.save(req.game_id, session, expected_version=req.version, ttl=SESSION_TTL)
        return {
            "game_state": _game_to_state(game, req.game_id, session.seed),
            "telemetry": {
                "computation_time": elapsed_ms,
                "depth": depth,
                "nodes_explored": nodes,
                "win_rate": None,
                "pit_played": hole,
                "agent": agent,
            },
        }


@router.get("/")
def root(request: Request):
    request.app.state.session_store.check()
    return {"status": "ok", "project": "AwaleAI"}


def create_app(db_path=None):
    application = FastAPI(title="AwaleAI API", version="1.1.0")
    application.state.session_store = SQLiteSessionStore(
        db_path if db_path is not None else os.environ.get(
            "AWALE_DB_PATH", str(Path(__file__).resolve().parents[1] / "var" / "sessions.sqlite3"),
        )
    )
    application.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
    )

    @application.middleware("http")
    async def prevent_session_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/game/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(StorageError)
    async def storage_error(request, exc):
        logger.error("Session storage failed for %s", request.url.path, exc_info=exc)
        return JSONResponse(status_code=503, content={"detail": "Le stockage des parties est indisponible. Réessayez plus tard."})

    @application.exception_handler(SessionNotFound)
    async def missing_session(request, exc):
        return JSONResponse(status_code=404, content={"detail": "Partie introuvable ou expirée."})

    @application.exception_handler(VersionConflict)
    async def stale_session(request, exc):
        return JSONResponse(status_code=409, content={"detail": "Le plateau a changé. Ce coup est périmé."})

    @application.exception_handler(SessionCapacity)
    async def session_capacity(request, exc):
        return JSONResponse(status_code=503, content={"detail": "Trop de parties actives. Réessayez plus tard."})

    application.include_router(router)
    return application


app = create_app()
