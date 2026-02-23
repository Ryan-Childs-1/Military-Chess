# app.py — Military Chess (Streamlit) — FULL FEATURE BUILD
# ------------------------------------------------------------
# Added (per request):
# ✅ Undo / Redo
# ✅ Fog of War (per-player visibility + "view as" selector)
# ✅ Bridges / Engineering (Infantry can build bridges over rivers)
# ✅ Stronger AI (minimax-ish search with evaluation + bridge actions)
#
# Run:
#   streamlit run app.py
# ------------------------------------------------------------

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, Any

import streamlit as st

# -----------------------------
# Config
# -----------------------------
st.set_page_config(page_title="Military Chess", page_icon="⚔️", layout="wide")

PLAYER_A = "Red"
PLAYER_B = "Blue"
PLAYERS = [PLAYER_A, PLAYER_B]

# Terrain types
T_PLAINS = "Plains"
T_FOREST = "Forest"
T_RIVER = "River"
T_ROCK = "Rock"
T_BRIDGE = "Bridge"  # engineering result

TERRAINS = [T_PLAINS, T_FOREST, T_RIVER, T_ROCK, T_BRIDGE]

# Pieces
P_INF = "Infantry"
P_CAV = "Cavalry"
P_ARM = "Armor"
PIECES = [P_INF, P_CAV, P_ARM]

# Stats (base)
BASE_STATS = {
    P_INF: dict(attack=2, defense=3),
    P_CAV: dict(attack=3, defense=2),
    P_ARM: dict(attack=4, defense=4),
}

# Board sizes offered
SIZES = [7, 9, 11]

# UI symbols
PIECE_SYMBOL = {
    (PLAYER_A, P_INF): "🟥🛡️",
    (PLAYER_A, P_CAV): "🟥🐎",
    (PLAYER_A, P_ARM): "🟥🛞",
    (PLAYER_B, P_INF): "🟦🛡️",
    (PLAYER_B, P_CAV): "🟦🐎",
    (PLAYER_B, P_ARM): "🟦🛞",
}

TERRAIN_SYMBOL = {
    T_PLAINS: "⬜",
    T_FOREST: "🌲",
    T_RIVER: "🌊",
    T_ROCK: "🪨",
    T_BRIDGE: "🪵",
}

ELEV_SYMBOL = {0: "0️⃣", 1: "1️⃣", 2: "2️⃣"}

# Fog-of-war vision radii
VISION = {
    P_INF: 2,
    P_CAV: 3,
    P_ARM: 2,
}

# -----------------------------
# Data structures
# -----------------------------
@dataclass
class Unit:
    owner: str
    kind: str
    fortified: bool = False
    crossed_river_this_turn: bool = False


@dataclass
class Cell:
    terrain: str = T_PLAINS
    elev: int = 0  # 0,1,2
    unit: Optional[Unit] = None


# -----------------------------
# Helpers
# -----------------------------
def in_bounds(n: int, r: int, c: int) -> bool:
    return 0 <= r < n and 0 <= c < n


def neighbors4(n: int, r: int, c: int) -> List[Tuple[int, int]]:
    out = []
    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        rr, cc = r + dr, c + dc
        if in_bounds(n, rr, cc):
            out.append((rr, cc))
    return out


def neighbors8(n: int, r: int, c: int) -> List[Tuple[int, int]]:
    out = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            rr, cc = r + dr, c + dc
            if in_bounds(n, rr, cc):
                out.append((rr, cc))
    return out


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def chebyshev(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def clone_board(board: List[List[Cell]]) -> List[List[Cell]]:
    n = len(board)
    new = [[Cell(terrain=board[r][c].terrain, elev=board[r][c].elev, unit=None) for c in range(n)] for r in range(n)]
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is not None:
                new[r][c].unit = Unit(
                    owner=u.owner,
                    kind=u.kind,
                    fortified=u.fortified,
                    crossed_river_this_turn=u.crossed_river_this_turn,
                )
    return new


# -----------------------------
# Undo/Redo state serialization
# -----------------------------
def serialize_state() -> Dict[str, Any]:
    board = st.session_state.board
    n = len(board)
    board_data = []
    for r in range(n):
        row = []
        for c in range(n):
            cell = board[r][c]
            if cell.unit is None:
                u = None
            else:
                u = {
                    "owner": cell.unit.owner,
                    "kind": cell.unit.kind,
                    "fortified": cell.unit.fortified,
                    "crossed": cell.unit.crossed_river_this_turn,
                }
            row.append({"terrain": cell.terrain, "elev": cell.elev, "unit": u})
        board_data.append(row)

    return {
        "n": n,
        "board": board_data,
        "turn": st.session_state.turn,
        "selected": st.session_state.selected,
        "mode": st.session_state.mode,
        "message": st.session_state.message,
        "move_made": st.session_state.move_made,
        "victory_mode": st.session_state.victory_mode,
        "target_pct": st.session_state.target_pct,
        "ai_enabled": st.session_state.ai_enabled,
        "ai_side": st.session_state.ai_side,
        "fog_enabled": st.session_state.fog_enabled,
        "view_as": st.session_state.view_as,
    }


def deserialize_state(s: Dict[str, Any]) -> None:
    n = s["n"]
    bd = s["board"]
    board = [[Cell() for _ in range(n)] for _ in range(n)]
    for r in range(n):
        for c in range(n):
            d = bd[r][c]
            cell = Cell(terrain=d["terrain"], elev=int(d["elev"]), unit=None)
            u = d["unit"]
            if u is not None:
                cell.unit = Unit(
                    owner=u["owner"],
                    kind=u["kind"],
                    fortified=bool(u["fortified"]),
                    crossed_river_this_turn=bool(u["crossed"]),
                )
            board[r][c] = cell

    st.session_state.board = board
    st.session_state.turn = s["turn"]
    st.session_state.selected = s["selected"]
    st.session_state.mode = s["mode"]
    st.session_state.message = s["message"]
    st.session_state.move_made = s["move_made"]
    st.session_state.victory_mode = s["victory_mode"]
    st.session_state.target_pct = s["target_pct"]
    st.session_state.ai_enabled = s["ai_enabled"]
    st.session_state.ai_side = s["ai_side"]
    st.session_state.fog_enabled = s["fog_enabled"]
    st.session_state.view_as = s["view_as"]


def push_undo():
    st.session_state.undo_stack.append(serialize_state())
    st.session_state.redo_stack.clear()


def do_undo():
    if not st.session_state.undo_stack:
        st.session_state.message = "Nothing to undo."
        return
    current = serialize_state()
    prev = st.session_state.undo_stack.pop()
    st.session_state.redo_stack.append(current)
    deserialize_state(prev)
    st.session_state.message = "Undid last action."


def do_redo():
    if not st.session_state.redo_stack:
        st.session_state.message = "Nothing to redo."
        return
    current = serialize_state()
    nxt = st.session_state.redo_stack.pop()
    st.session_state.undo_stack.append(current)
    deserialize_state(nxt)
    st.session_state.message = "Redid action."


# -----------------------------
# Terrain generation
# -----------------------------
def generate_map(n: int, seed: int, forest_pct: float, rock_pct: float, river_count: int) -> List[List[Cell]]:
    rng = random.Random(seed)
    board = [[Cell() for _ in range(n)] for _ in range(n)]

    peaks = max(2, n // 3)
    elev = [[0 for _ in range(n)] for _ in range(n)]
    for _ in range(peaks):
        pr = rng.randrange(n)
        pc = rng.randrange(n)
        elev[pr][pc] = 2
        for rr, cc in neighbors8(n, pr, pc):
            elev[rr][cc] = max(elev[rr][cc], 1)

    for _ in range(2):
        newe = [[elev[r][c] for c in range(n)] for r in range(n)]
        for r in range(n):
            for c in range(n):
                s = elev[r][c]
                for rr, cc in neighbors4(n, r, c):
                    s += elev[rr][cc]
                avg = s / (1 + len(neighbors4(n, r, c)))
                if avg >= 1.35:
                    newe[r][c] = 2
                elif avg >= 0.65:
                    newe[r][c] = 1
                else:
                    newe[r][c] = 0
        elev = newe

    for r in range(n):
        for c in range(n):
            board[r][c].elev = elev[r][c]

    # Rivers (random walk)
    for _ in range(river_count):
        horizontal = rng.random() < 0.5
        if horizontal:
            r = rng.randrange(n)
            c = 0
            board[r][c].terrain = T_RIVER
            while c < n - 1:
                step = rng.choice([(0, 1), (-1, 1), (1, 1)])
                rr, cc = r + step[0], c + step[1]
                rr = max(0, min(n - 1, rr))
                r, c = rr, cc
                board[r][c].terrain = T_RIVER
        else:
            c = rng.randrange(n)
            r = 0
            board[r][c].terrain = T_RIVER
            while r < n - 1:
                step = rng.choice([(1, 0), (1, -1), (1, 1)])
                rr, cc = r + step[0], c + step[1]
                cc = max(0, min(n - 1, cc))
                r, c = rr, cc
                board[r][c].terrain = T_RIVER

    coords = [(r, c) for r in range(n) for c in range(n) if board[r][c].terrain != T_RIVER]
    rng.shuffle(coords)

    rock_n = int(len(coords) * rock_pct)
    forest_n = int(len(coords) * forest_pct)

    for i, (r, c) in enumerate(coords):
        if i < rock_n:
            board[r][c].terrain = T_ROCK
        elif i < rock_n + forest_n:
            if board[r][c].terrain == T_PLAINS:
                board[r][c].terrain = T_FOREST

    return board


# -----------------------------
# Initial setup
# -----------------------------
def place_starting_units(board: List[List[Cell]], seed: int) -> None:
    rng = random.Random(seed)
    n = len(board)

    def valid_start_cell(r: int, c: int) -> bool:
        t = board[r][c].terrain
        return t not in (T_RIVER, T_ROCK) and board[r][c].unit is None

    for r in range(n):
        for c in range(n):
            board[r][c].unit = None

    blue_rows = [0, 1]
    red_rows = [n - 2, n - 1]
    lineup = [(P_ARM, 2), (P_CAV, 3), (P_INF, 6)]

    def place_for(owner: str, rows: List[int]) -> None:
        cells = [(r, c) for r in rows for c in range(n) if valid_start_cell(r, c)]
        rng.shuffle(cells)

        needed = []
        for kind, k in lineup:
            needed += [kind] * k

        spill = 0
        while len(cells) < len(needed) and spill < n:
            r = (max(rows) + 1 + spill) if owner == PLAYER_B else (min(rows) - 1 - spill)
            if 0 <= r < n:
                cells += [(r, c) for c in range(n) if valid_start_cell(r, c)]
                rng.shuffle(cells)
            spill += 1

        for kind in needed:
            if not cells:
                break
            r, c = cells.pop()
            board[r][c].unit = Unit(owner=owner, kind=kind)

    place_for(PLAYER_B, blue_rows)
    place_for(PLAYER_A, red_rows)


# -----------------------------
# Control / Territory / Supply
# -----------------------------
def compute_control(board: List[List[Cell]]) -> List[List[Optional[str]]]:
    n = len(board)
    ctrl_a = [[False] * n for _ in range(n)]
    ctrl_b = [[False] * n for _ in range(n)]

    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is not None:
                if u.owner == PLAYER_A:
                    ctrl_a[r][c] = True
                else:
                    ctrl_b[r][c] = True

    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is not None and u.kind == P_INF:
                for rr, cc in neighbors8(n, r, c):
                    if u.owner == PLAYER_A:
                        ctrl_a[rr][cc] = True
                    else:
                        ctrl_b[rr][cc] = True

    control = [[None] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            if ctrl_a[r][c] and ctrl_b[r][c]:
                control[r][c] = None
            elif ctrl_a[r][c]:
                control[r][c] = PLAYER_A
            elif ctrl_b[r][c]:
                control[r][c] = PLAYER_B
            else:
                control[r][c] = None
    return control


def has_supply(board: List[List[Cell]], control: List[List[Optional[str]]], r: int, c: int) -> bool:
    n = len(board)
    u = board[r][c].unit
    if u is None:
        return False

    owner = u.owner
    target_row = 0 if owner == PLAYER_B else (n - 1)

    from collections import deque

    def ok(rr: int, cc: int) -> bool:
        cell = board[rr][cc]
        if cell.terrain == T_ROCK:
            return False
        if cell.unit is not None and cell.unit.owner == owner:
            return True
        return control[rr][cc] == owner

    q = deque()
    seen = set()
    q.append((r, c))
    seen.add((r, c))

    while q:
        rr, cc = q.popleft()
        if rr == target_row:
            return True
        for nr, nc in neighbors4(n, rr, cc):
            if (nr, nc) in seen:
                continue
            if ok(nr, nc):
                seen.add((nr, nc))
                q.append((nr, nc))
    return False


# -----------------------------
# Engineering: build bridges
# -----------------------------
def can_build_bridge(board: List[List[Cell]], r: int, c: int) -> List[Tuple[int, int]]:
    """
    Infantry-only action.
    Can build a bridge on an adjacent river tile (4-neigh) that is currently River.
    Bridge becomes passable for Armor too.
    """
    n = len(board)
    u = board[r][c].unit
    if u is None or u.kind != P_INF:
        return []
    out = []
    for rr, cc in neighbors4(n, r, c):
        if board[rr][cc].terrain == T_RIVER:
            # must be empty to build
            if board[rr][cc].unit is None:
                out.append((rr, cc))
    return out


def apply_build_bridge(board: List[List[Cell]], r: int, c: int, rr: int, cc: int) -> str:
    u = board[r][c].unit
    if u is None or u.kind != P_INF:
        return "Only Infantry can build bridges."
    if board[rr][cc].terrain != T_RIVER or board[rr][cc].unit is not None:
        return "Illegal bridge location."
    board[rr][cc].terrain = T_BRIDGE
    return f"{u.owner} Infantry built a bridge at ({rr},{cc})."


# -----------------------------
# Movement rules
# -----------------------------
def cell_blocked_for_move(cell: Cell, unit: Unit) -> bool:
    if cell.unit is not None:
        return True
    if cell.terrain == T_ROCK:
        return True
    if cell.terrain == T_RIVER and unit.kind == P_ARM:
        return True
    return False


def legal_moves(board: List[List[Cell]], r: int, c: int) -> List[Tuple[int, int]]:
    n = len(board)
    u = board[r][c].unit
    if u is None:
        return []

    def end_ok(rr: int, cc: int) -> bool:
        if board[rr][cc].terrain == T_FOREST and u.kind == P_CAV:
            return False
        return True

    if u.kind == P_INF:
        out = []
        for rr, cc in neighbors8(n, r, c):
            if cell_blocked_for_move(board[rr][cc], u):
                continue
            if not end_ok(rr, cc):
                continue
            out.append((rr, cc))
        return out

    if u.kind == P_ARM:
        out = []
        for rr, cc in neighbors4(n, r, c):
            if cell_blocked_for_move(board[rr][cc], u):
                continue
            if not end_ok(rr, cc):
                continue
            out.append((rr, cc))
        return out

    if u.kind == P_CAV:
        out = []

        for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2),
                       (1, -2), (1, 2), (2, -1), (2, 1)]:
            rr, cc = r + dr, c + dc
            if not in_bounds(n, rr, cc):
                continue
            if cell_blocked_for_move(board[rr][cc], u):
                continue
            if not end_ok(rr, cc):
                continue
            out.append((rr, cc))

        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            rr, cc = r, c
            for _ in range(3):
                rr += dr
                cc += dc
                if not in_bounds(n, rr, cc):
                    break
                if board[rr][cc].terrain == T_ROCK:
                    break
                if board[rr][cc].unit is not None:
                    break
                if not end_ok(rr, cc):
                    continue
                out.append((rr, cc))

        return list(dict.fromkeys(out))

    return []


# -----------------------------
# Attack rules
# -----------------------------
def line_of_sight_clear(board: List[List[Cell]], a: Tuple[int, int], b: Tuple[int, int]) -> bool:
    n = len(board)
    r1, c1 = a
    r2, c2 = b
    if r1 != r2 and c1 != c2:
        return False
    if r1 == r2:
        step = 1 if c2 > c1 else -1
        for cc in range(c1 + step, c2, step):
            cell = board[r1][cc]
            if cell.terrain in (T_ROCK, T_FOREST):
                return False
            if cell.unit is not None:
                return False
        return True
    else:
        step = 1 if r2 > r1 else -1
        for rr in range(r1 + step, r2, step):
            cell = board[rr][c1]
            if cell.terrain in (T_ROCK, T_FOREST):
                return False
            if cell.unit is not None:
                return False
        return True


def legal_attacks(board: List[List[Cell]], r: int, c: int) -> List[Tuple[int, int]]:
    n = len(board)
    u = board[r][c].unit
    if u is None:
        return []
    if u.crossed_river_this_turn:
        return []

    out = []
    if u.kind in (P_INF, P_CAV):
        for rr, cc in neighbors8(n, r, c):
            v = board[rr][cc].unit
            if v is not None and v.owner != u.owner:
                out.append((rr, cc))
        return out

    if u.kind == P_ARM:
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            for dist in (1, 2):
                rr, cc = r + dr * dist, c + dc * dist
                if not in_bounds(n, rr, cc):
                    continue
                v = board[rr][cc].unit
                if v is None or v.owner == u.owner:
                    continue
                if line_of_sight_clear(board, (r, c), (rr, cc)):
                    out.append((rr, cc))
        return out

    return []


def elevation_attack_bonus(attacker: Unit, from_cell: Cell, to_cell: Cell) -> int:
    if attacker.kind == P_ARM and from_cell.elev > to_cell.elev:
        return 2
    if attacker.kind == P_CAV and from_cell.elev > to_cell.elev:
        return 1
    return 0


def elevation_defense_bonus(defender: Unit, def_cell: Cell) -> int:
    if defender.kind == P_INF:
        return def_cell.elev
    return 0


def fortify_defense_bonus(defender: Unit) -> int:
    return 2 if defender.fortified else 0


def supply_penalty(u: Unit, supplied: bool) -> Tuple[int, int]:
    if supplied:
        return (0, 0)
    return (0, -1)


def resolve_attack(board: List[List[Cell]], attacker_pos: Tuple[int, int], target_pos: Tuple[int, int], control: List[List[Optional[str]]]) -> str:
    ar, ac = attacker_pos
    tr, tc = target_pos
    A = board[ar][ac].unit
    D = board[tr][tc].unit
    if A is None or D is None:
        return "Attack failed (missing unit)."
    if A.owner == D.owner:
        return "Attack failed (friendly unit)."

    a_sup = has_supply(board, control, ar, ac)
    d_sup = has_supply(board, control, tr, tc)

    a_attack = BASE_STATS[A.kind]["attack"]
    d_def = BASE_STATS[D.kind]["defense"]

    a_attack += elevation_attack_bonus(A, board[ar][ac], board[tr][tc])
    d_def += elevation_defense_bonus(D, board[tr][tc])
    d_def += fortify_defense_bonus(D)

    a_ad, _ = supply_penalty(A, a_sup)
    _, d_dd = supply_penalty(D, d_sup)
    a_attack += a_ad
    d_def += d_dd

    if A.kind == P_ARM and not a_sup:
        if manhattan((ar, ac), (tr, tc)) > 1:
            return "Armor is out of supply and cannot fire at range."

    if a_attack > d_def:
        board[tr][tc].unit = None
        return f"{A.owner} {A.kind} destroyed {D.owner} {D.kind}."
    elif a_attack == d_def:
        board[tr][tc].unit = None
        board[ar][ac].unit = None
        return f"Mutual destruction: {A.owner} {A.kind} and {D.owner} {D.kind} removed."
    else:
        return f"Attack repelled: {A.owner} {A.kind} failed to destroy {D.owner} {D.kind}."


# -----------------------------
# Turn / Actions
# -----------------------------
def end_turn_cleanup(board: List[List[Cell]]) -> None:
    n = len(board)
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is not None:
                u.crossed_river_this_turn = False


def score_highground_control(board: List[List[Cell]], control: List[List[Optional[str]]]) -> Dict[str, int]:
    n = len(board)
    scores = {PLAYER_A: 0, PLAYER_B: 0}
    for r in range(n):
        for c in range(n):
            if board[r][c].elev == 2:
                owner = control[r][c]
                if owner in scores:
                    scores[owner] += 1
    return scores


def count_units(board: List[List[Cell]]) -> Dict[str, Dict[str, int]]:
    n = len(board)
    out = {PLAYER_A: {k: 0 for k in PIECES}, PLAYER_B: {k: 0 for k in PIECES}}
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is not None:
                out[u.owner][u.kind] += 1
    return out


def check_victory(board: List[List[Cell]], control: List[List[Optional[str]]], victory_mode: str, highground_target: float = 0.60) -> Optional[str]:
    n = len(board)

    if victory_mode == "Territory (Highground %)":
        total_high = sum(1 for r in range(n) for c in range(n) if board[r][c].elev == 2)
        if total_high == 0:
            return None
        scores = score_highground_control(board, control)
        for p in PLAYERS:
            if scores[p] / total_high >= highground_target:
                return p
        return None

    if victory_mode == "Attrition (No Armor+Cavalry)":
        units = count_units(board)
        for p in PLAYERS:
            opp = PLAYER_A if p == PLAYER_B else PLAYER_B
            if units[opp][P_ARM] == 0 and units[opp][P_CAV] == 0:
                return p
        return None

    if victory_mode == "Encirclement (5+ Unsupplied)":
        n_unsup = {PLAYER_A: 0, PLAYER_B: 0}
        for r in range(n):
            for c in range(n):
                u = board[r][c].unit
                if u is None:
                    continue
                supplied = has_supply(board, control, r, c)
                if not supplied:
                    n_unsup[u.owner] += 1
        if n_unsup[PLAYER_A] >= 5:
            return PLAYER_B
        if n_unsup[PLAYER_B] >= 5:
            return PLAYER_A
        return None

    return None


# -----------------------------
# Fog of War
# -----------------------------
def compute_visibility(board: List[List[Cell]], viewer: str) -> List[List[bool]]:
    """
    Visible if within Chebyshev radius VISION[kind] of any viewer unit.
    Additionally, the unit's own tile is visible (obvious).
    """
    n = len(board)
    vis = [[False] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is None or u.owner != viewer:
                continue
            rad = VISION.get(u.kind, 2)
            for rr in range(max(0, r - rad), min(n, r + rad + 1)):
                for cc in range(max(0, c - rad), min(n, c + rad + 1)):
                    if chebyshev((r, c), (rr, cc)) <= rad:
                        vis[rr][cc] = True
    return vis


# -----------------------------
# Stronger AI (minimax-ish)
# -----------------------------
def sim_center_bonus(n: int, r: int, c: int) -> float:
    cr = (n - 1) / 2.0
    cc = (n - 1) / 2.0
    d = abs(r - cr) + abs(c - cc)
    return max(0.0, (n / 2.0 - d) / (n / 2.0))


def material_value(kind: str) -> float:
    # tuned roughly: Armor > Cavalry > Infantry
    return {P_INF: 2.0, P_CAV: 3.0, P_ARM: 4.5}.get(kind, 0.0)


def evaluate_position(board: List[List[Cell]], player: str, victory_mode: str, target_pct: float) -> float:
    """
    Heuristic:
    + material balance
    + highground control (especially in territory mode)
    + supplied units bonus / unsupplied penalty
    + piece activity (center + elevation)
    + bridge utility (bridges owned indirectly by enabling Armor crossings)
    """
    n = len(board)
    control = compute_control(board)
    units = count_units(board)
    scores_high = score_highground_control(board, control)

    opp = PLAYER_A if player == PLAYER_B else PLAYER_B

    # Material
    mat_p = sum(units[player][k] * material_value(k) for k in PIECES)
    mat_o = sum(units[opp][k] * material_value(k) for k in PIECES)
    score = 3.0 * (mat_p - mat_o)

    # Highground
    total_high = sum(1 for r in range(n) for c in range(n) if board[r][c].elev == 2)
    if total_high > 0:
        hg_p = scores_high[player] / total_high
        hg_o = scores_high[opp] / total_high
        w = 10.0 if victory_mode == "Territory (Highground %)" else 4.0
        score += w * (hg_p - hg_o)
        if victory_mode == "Territory (Highground %)":
            # nudge toward crossing target threshold
            score += 6.0 * (hg_p - target_pct)

    # Supply
    sup_p, sup_o = 0, 0
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is None:
                continue
            supplied = has_supply(board, control, r, c)
            if u.owner == player:
                sup_p += 1 if supplied else -1
            else:
                sup_o += 1 if supplied else -1
    score += 1.2 * (sup_p - sup_o)

    # Activity: center + elevation for all units
    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is None:
                continue
            a = 0.25 * sim_center_bonus(n, r, c) + 0.20 * (board[r][c].elev)
            if u.owner == player:
                score += a
            else:
                score -= a

    # Bridges: count bridges (small bonus to side with more Armor, since bridges help Armor most)
    bridges = sum(1 for r in range(n) for c in range(n) if board[r][c].terrain == T_BRIDGE)
    score += 0.15 * bridges * (units[player][P_ARM] - units[opp][P_ARM])

    return score


def apply_action_sim(board: List[List[Cell]], act: Tuple[str, Tuple[int, int], Optional[Tuple[int, int]]], player: str) -> bool:
    """
    Returns True if action applied.
    Actions:
      ("fortify", (r,c), None)
      ("move", (r,c), (rr,cc))
      ("attack", (r,c), (tr,tc))
      ("bridge", (r,c), (rr,cc))  # build bridge at (rr,cc)
    """
    kind, src, dst = act
    n = len(board)
    sr, sc = src
    if not in_bounds(n, sr, sc):
        return False
    u = board[sr][sc].unit
    if u is None or u.owner != player:
        return False

    if kind == "fortify":
        if u.kind != P_INF or u.fortified:
            return False
        u.fortified = True
        return True

    if kind == "bridge":
        if u.kind != P_INF or dst is None:
            return False
        rr, cc = dst
        if not in_bounds(n, rr, cc):
            return False
        if (rr, cc) not in can_build_bridge(board, sr, sc):
            return False
        apply_build_bridge(board, sr, sc, rr, cc)
        u.fortified = False
        return True

    if kind == "move" and dst is not None:
        rr, cc = dst
        if (rr, cc) not in legal_moves(board, sr, sc):
            return False
        crossed = board[rr][cc].terrain == T_RIVER
        board[rr][cc].unit = u
        board[sr][sc].unit = None
        u.fortified = False
        u.crossed_river_this_turn = crossed
        return True

    if kind == "attack" and dst is not None:
        tr, tc = dst
        if (tr, tc) not in legal_attacks(board, sr, sc):
            return False
        control = compute_control(board)
        _ = resolve_attack(board, (sr, sc), (tr, tc), control)
        return True

    return False


def all_legal_actions(board: List[List[Cell]], player: str) -> List[Tuple[str, Tuple[int, int], Optional[Tuple[int, int]]]]:
    n = len(board)
    actions = []

    for r in range(n):
        for c in range(n):
            u = board[r][c].unit
            if u is None or u.owner != player:
                continue

            # fortify
            if u.kind == P_INF and not u.fortified:
                actions.append(("fortify", (r, c), None))

            # engineering (bridges)
            if u.kind == P_INF:
                for rr, cc in can_build_bridge(board, r, c):
                    actions.append(("bridge", (r, c), (rr, cc)))

            # moves
            for rr, cc in legal_moves(board, r, c):
                actions.append(("move", (r, c), (rr, cc)))

            # attacks
            for tr, tc in legal_attacks(board, r, c):
                actions.append(("attack", (r, c), (tr, tc)))

    # lightweight ordering: attacks first, then bridge, then move, then fortify
    pri = {"attack": 0, "bridge": 1, "move": 2, "fortify": 3}
    actions.sort(key=lambda x: pri.get(x[0], 9))
    return actions


def minimax_pick(board: List[List[Cell]], player: str, depth: int, victory_mode: str, target_pct: float) -> Tuple[Optional[Tuple[str, Tuple[int, int], Optional[Tuple[int, int]]]], float]:
    opp = PLAYER_A if player == PLAYER_B else PLAYER_B

    control = compute_control(board)
    winner = check_victory(board, control, victory_mode, highground_target=target_pct)
    if winner is not None:
        # large terminal
        if winner == player:
            return None, 1e6
        else:
            return None, -1e6

    if depth == 0:
        return None, evaluate_position(board, player, victory_mode, target_pct)

    best_act = None
    best_val = -1e18

    actions = all_legal_actions(board, player)
    if not actions:
        return None, evaluate_position(board, player, victory_mode, target_pct) - 5.0

    # beam a bit to keep it fast on 11x11
    # evaluate quick to keep top K
    K = 40 if len(board) <= 9 else 28
    scored = []
    for act in actions:
        sim = clone_board(board)
        ok = apply_action_sim(sim, act, player)
        if not ok:
            continue
        # quick eval on resulting position (player perspective)
        v = evaluate_position(sim, player, victory_mode, target_pct)
        scored.append((v, act))
    scored.sort(key=lambda x: x[0], reverse=True)
    candidates = [act for _, act in scored[:K]] if scored else actions[:K]

    for act in candidates:
        sim = clone_board(board)
        if not apply_action_sim(sim, act, player):
            continue

        # Opponent response
        _, opp_val = minimax_response(sim, opp, depth - 1, victory_mode, target_pct, player)
        val = -opp_val  # negamax transform

        if val > best_val:
            best_val = val
            best_act = act

    return best_act, best_val


def minimax_response(board: List[List[Cell]], player: str, depth: int, victory_mode: str, target_pct: float, root_player: str) -> Tuple[Optional[Tuple[str, Tuple[int, int], Optional[Tuple[int, int]]]], float]:
    """
    Same as minimax_pick but evaluation from root_player perspective.
    Negamax structure: value for current player is -value for opponent.
    """
    opp = PLAYER_A if player == PLAYER_B else PLAYER_B

    control = compute_control(board)
    winner = check_victory(board, control, victory_mode, highground_target=target_pct)
    if winner is not None:
        if winner == root_player:
            return None, 1e6
        else:
            return None, -1e6

    if depth == 0:
        return None, evaluate_position(board, root_player, victory_mode, target_pct)

    actions = all_legal_actions(board, player)
    if not actions:
        return None, evaluate_position(board, root_player, victory_mode, target_pct)

    best_val = -1e18
    best_act = None

    K = 36 if len(board) <= 9 else 24
    scored = []
    for act in actions:
        sim = clone_board(board)
        ok = apply_action_sim(sim, act, player)
        if not ok:
            continue
        v = evaluate_position(sim, root_player, victory_mode, target_pct)
        scored.append((v, act))
    scored.sort(key=lambda x: x[0], reverse=True)
    candidates = [act for _, act in scored[:K]] if scored else actions[:K]

    for act in candidates:
        sim = clone_board(board)
        if not apply_action_sim(sim, act, player):
            continue
        # next layer
        _, nxt_val = minimax_response(sim, opp, depth - 1, victory_mode, target_pct, root_player)
        # current player tries to minimize root_player if current != root_player
        # but using root_player evaluation directly: choose best for root_player if player==root_player else worst.
        val = nxt_val
        if player == root_player:
            if val > best_val:
                best_val, best_act = val, act
        else:
            # opponent tries to reduce root player's score
            if -val > best_val:
                best_val, best_act = -val, act

    if player == root_player:
        return best_act, best_val
    else:
        # for opponent layer we stored negated; return un-negated estimate
        return best_act, -best_val


def ai_take_turn(board: List[List[Cell]], player: str, depth: int, victory_mode: str, target_pct: float) -> str:
    act, _ = minimax_pick(board, player, depth=depth, victory_mode=victory_mode, target_pct=target_pct)
    if act is None:
        return f"AI ({player}) has no meaningful action."

    kind, src, dst = act
    sr, sc = src
    if kind == "fortify":
        u = board[sr][sc].unit
        if u is not None:
            u.fortified = True
        return f"AI: {player} fortified Infantry at ({sr},{sc})."

    if kind == "bridge" and dst is not None:
        rr, cc = dst
        msg = apply_build_bridge(board, sr, sc, rr, cc)
        u = board[sr][sc].unit
        if u is not None:
            u.fortified = False
        return f"AI: {msg}"

    if kind == "move" and dst is not None:
        rr, cc = dst
        u = board[sr][sc].unit
        if u is None:
            return "AI move failed."
        crossed = board[rr][cc].terrain == T_RIVER
        board[rr][cc].unit = u
        board[sr][sc].unit = None
        u.fortified = False
        u.crossed_river_this_turn = crossed
        return f"AI: {player} moved {u.kind} ({sr},{sc}) → ({rr},{cc})."

    if kind == "attack" and dst is not None:
        control = compute_control(board)
        msg = resolve_attack(board, src, dst, control)
        return f"AI: {msg}"

    return "AI did nothing."


# -----------------------------
# Rendering
# -----------------------------
def cell_label(cell: Cell, show_control_owner: Optional[str]) -> str:
    if cell.unit is not None:
        u = cell.unit
        return PIECE_SYMBOL[(u.owner, u.kind)]

    base = TERRAIN_SYMBOL.get(cell.terrain, "⬜")
    elev = ELEV_SYMBOL.get(cell.elev, "0️⃣")
    if show_control_owner == PLAYER_A:
        return f"🟥{base}{elev}"
    if show_control_owner == PLAYER_B:
        return f"🟦{base}{elev}"
    return f"{base}{elev}"


def reset_selection():
    st.session_state.selected = None
    st.session_state.mode = "select"
    st.session_state.message = ""


def init_state():
    if "board" not in st.session_state:
        st.session_state.board = None
    if "n" not in st.session_state:
        st.session_state.n = 9
    if "seed" not in st.session_state:
        st.session_state.seed = 42
    if "turn" not in st.session_state:
        st.session_state.turn = PLAYER_A
    if "selected" not in st.session_state:
        st.session_state.selected = None
    if "mode" not in st.session_state:
        st.session_state.mode = "select"
    if "message" not in st.session_state:
        st.session_state.message = ""
    if "victory_mode" not in st.session_state:
        st.session_state.victory_mode = "Territory (Highground %)"
    if "target_pct" not in st.session_state:
        st.session_state.target_pct = 0.60
    if "ai_enabled" not in st.session_state:
        st.session_state.ai_enabled = False
    if "ai_side" not in st.session_state:
        st.session_state.ai_side = PLAYER_B
    if "ai_depth" not in st.session_state:
        st.session_state.ai_depth = 2  # stronger than old heuristic
    if "fog_enabled" not in st.session_state:
        st.session_state.fog_enabled = True
    if "view_as" not in st.session_state:
        st.session_state.view_as = "Current Player"
    if "move_made" not in st.session_state:
        st.session_state.move_made = False
    if "undo_stack" not in st.session_state:
        st.session_state.undo_stack = []
    if "redo_stack" not in st.session_state:
        st.session_state.redo_stack = []


def new_game(n: int, seed: int, forest_pct: float, rock_pct: float, river_count: int):
    board = generate_map(n=n, seed=seed, forest_pct=forest_pct, rock_pct=rock_pct, river_count=river_count)
    place_starting_units(board, seed=seed + 7)
    st.session_state.board = board
    st.session_state.turn = PLAYER_A
    st.session_state.move_made = False
    st.session_state.undo_stack.clear()
    st.session_state.redo_stack.clear()
    reset_selection()
    st.session_state.message = "New game started."


def next_turn():
    end_turn_cleanup(st.session_state.board)
    st.session_state.turn = PLAYER_B if st.session_state.turn == PLAYER_A else PLAYER_A
    st.session_state.move_made = False
    reset_selection()


def apply_fortify(r: int, c: int):
    board = st.session_state.board
    u = board[r][c].unit
    if u is None or u.owner != st.session_state.turn or u.kind != P_INF:
        st.session_state.message = "You can only fortify your Infantry."
        return
    if u.fortified:
        st.session_state.message = "That Infantry is already fortified."
        return
    push_undo()
    u.fortified = True
    st.session_state.move_made = True
    st.session_state.message = f"{u.owner} fortified Infantry at ({r},{c})."


def apply_move(src: Tuple[int, int], dst: Tuple[int, int]):
    board = st.session_state.board
    r, c = src
    rr, cc = dst
    u = board[r][c].unit
    if u is None:
        st.session_state.message = "Move failed: no unit selected."
        return
    if u.owner != st.session_state.turn:
        st.session_state.message = "Move failed: not your unit."
        return
    moves = legal_moves(board, r, c)
    if (rr, cc) not in moves:
        st.session_state.message = "Illegal move."
        return

    push_undo()
    crossed = board[rr][cc].terrain == T_RIVER
    board[rr][cc].unit = u
    board[r][c].unit = None
    u.fortified = False
    u.crossed_river_this_turn = crossed
    st.session_state.move_made = True
    st.session_state.message = f"{u.owner} moved {u.kind} ({r},{c}) → ({rr},{cc})."


def apply_attack(src: Tuple[int, int], dst: Tuple[int, int]):
    board = st.session_state.board
    control = compute_control(board)
    push_undo()
    msg = resolve_attack(board, src, dst, control)
    st.session_state.move_made = True
    st.session_state.message = msg


def apply_bridge(src: Tuple[int, int], dst: Tuple[int, int]):
    board = st.session_state.board
    sr, sc = src
    rr, cc = dst
    u = board[sr][sc].unit
    if u is None or u.owner != st.session_state.turn or u.kind != P_INF:
        st.session_state.message = "Bridge-building requires selecting your Infantry."
        return
    if (rr, cc) not in can_build_bridge(board, sr, sc):
        st.session_state.message = "Illegal bridge target."
        return
    push_undo()
    msg = apply_build_bridge(board, sr, sc, rr, cc)
    u.fortified = False
    st.session_state.move_made = True
    st.session_state.message = msg


def maybe_ai_response():
    if not st.session_state.ai_enabled:
        return
    if st.session_state.turn != st.session_state.ai_side:
        return
    # AI gets exactly 1 action
    push_undo()
    msg = ai_take_turn(
        st.session_state.board,
        st.session_state.turn,
        depth=int(st.session_state.ai_depth),
        victory_mode=st.session_state.victory_mode,
        target_pct=float(st.session_state.target_pct),
    )
    st.session_state.message = msg
    st.session_state.move_made = True


# -----------------------------
# App UI
# -----------------------------
init_state()

with st.sidebar:
    st.title("⚔️ Military Chess")
    st.caption("Terrain + elevation + supply lines, with 3 unit types — now with Undo, Fog, Bridges, and a stronger AI.")

    st.subheader("Game Setup")
    n = st.selectbox("Board size", SIZES, index=SIZES.index(st.session_state.n) if st.session_state.n in SIZES else 1)
    seed = st.number_input("Map seed", value=int(st.session_state.seed), step=1)

    forest_pct = st.slider("Forest density", 0.0, 0.40, 0.18, 0.01)
    rock_pct = st.slider("Rock density", 0.0, 0.25, 0.07, 0.01)
    river_count = st.slider("Number of rivers", 0, 3, 1, 1)

    if st.button("🆕 New Game", use_container_width=True):
        st.session_state.n = int(n)
        st.session_state.seed = int(seed)
        new_game(n=int(n), seed=int(seed), forest_pct=float(forest_pct), rock_pct=float(rock_pct), river_count=int(river_count))

    st.divider()

    st.subheader("Victory Mode")
    st.session_state.victory_mode = st.selectbox(
        "Choose victory condition",
        ["Territory (Highground %)", "Attrition (No Armor+Cavalry)", "Encirclement (5+ Unsupplied)"],
        index=["Territory (Highground %)", "Attrition (No Armor+Cavalry)", "Encirclement (5+ Unsupplied)"].index(st.session_state.victory_mode),
    )
    st.session_state.target_pct = st.slider("Highground target % (Territory mode)", 0.40, 0.80, float(st.session_state.target_pct), 0.05)

    st.divider()

    st.subheader("Fog of War")
    st.session_state.fog_enabled = st.toggle("Enable Fog of War", value=bool(st.session_state.fog_enabled))
    st.session_state.view_as = st.selectbox("View as", ["Current Player", PLAYER_A, PLAYER_B, "Omniscient"], index=["Current Player", PLAYER_A, PLAYER_B, "Omniscient"].index(st.session_state.view_as))

    st.divider()

    st.subheader("AI Opponent")
    st.session_state.ai_enabled = st.toggle("Enable AI", value=bool(st.session_state.ai_enabled))
    st.session_state.ai_side = st.selectbox("AI plays as", PLAYERS, index=PLAYERS.index(st.session_state.ai_side))
    st.session_state.ai_depth = st.slider("AI strength (search depth)", 1, 3, int(st.session_state.ai_depth), 1)

    st.divider()

    st.subheader("Controls")
    st.write("One action per turn: **Move**, **Attack**, **Fortify**, or **Build Bridge**.")
    st.write("Use **Undo/Redo** freely to test lines.")

    with st.expander("Rules (Quick)"):
        st.markdown(
            """
**Units**
- **Infantry (🛡️)**: Moves 1 (8-dir). Attacks adjacent. Can **Fortify** for +2 defense. Can **Build Bridge** on adjacent 🌊.
- **Cavalry (🐎)**: Moves like a **knight** OR straight up to 3 (no jumping). Cannot end in 🌲. Attacks adjacent.
- **Armor (🛞)**: Moves 1 orthogonal. Attacks 1–2 orthogonal with line-of-sight (blocked by 🌲 or 🪨 or units). Cannot enter 🌊 unless bridged.

**Engineering**
- Infantry can convert an adjacent 🌊 into 🪵 **Bridge** (must be empty). Bridge is passable for Armor.

**Terrain**
- 🌊 River: Infantry/Cavalry may enter; Armor cannot (unless 🪵 Bridge).
- 🌲 Forest: blocks Armor LOS; Cavalry cannot end here.
- 🪨 Rock: impassable and blocks LOS.

**Elevation**
- Infantry: +1 defense per elevation level.
- Cavalry: +1 attack downhill.
- Armor: +2 attack if firing downhill (higher elev than target).

**Supply**
- Supplied if a path through controlled cells reaches home edge:
  - Blue → top row
  - Red → bottom row
- Out of supply: -1 defense; Armor out of supply cannot fire at range.

**Fog of War**
- You only see tiles within vision radius of your units (Inf 2, Cav 3, Arm 2).
"""
        )

# Ensure board exists
if st.session_state.board is None:
    st.info("Set up a new game in the sidebar to begin.")
    st.stop()

board = st.session_state.board
n = len(board)
control = compute_control(board)

# Determine viewer for fog
if st.session_state.view_as == "Current Player":
    viewer = st.session_state.turn
elif st.session_state.view_as in (PLAYER_A, PLAYER_B):
    viewer = st.session_state.view_as
else:
    viewer = "Omniscient"

vis = [[True] * n for _ in range(n)]
if st.session_state.fog_enabled and viewer in (PLAYER_A, PLAYER_B):
    vis = compute_visibility(board, viewer)

# Victory check
winner = check_victory(board, control, st.session_state.victory_mode, highground_target=float(st.session_state.target_pct))

top_left, top_right = st.columns([2, 1], vertical_alignment="top")

with top_left:
    st.header("Battlefield")
    st.caption(f"Turn: **{st.session_state.turn}**  |  Mode: **{st.session_state.mode}**  |  Viewer: **{viewer}**")

with top_right:
    scores = score_highground_control(board, control)
    units = count_units(board)
    st.subheader("Status")
    st.write(f"Highground control — {PLAYER_A}: **{scores[PLAYER_A]}**, {PLAYER_B}: **{scores[PLAYER_B]}**")
    st.write(f"{PLAYER_A} units: 🛡️ {units[PLAYER_A][P_INF]}  🐎 {units[PLAYER_A][P_CAV]}  🛞 {units[PLAYER_A][P_ARM]}")
    st.write(f"{PLAYER_B} units: 🛡️ {units[PLAYER_B][P_INF]}  🐎 {units[PLAYER_B][P_CAV]}  🛞 {units[PLAYER_B][P_ARM]}")

# Action panel
action_bar = st.container()
with action_bar:
    c1, c2, c3, c4, c5, c6, c7 = st.columns([1, 1, 1, 1, 1, 1, 2], vertical_alignment="center")

    with c1:
        if st.button("↩️ Undo", use_container_width=True, disabled=winner is not None):
            do_undo()
            st.rerun()
    with c2:
        if st.button("↪️ Redo", use_container_width=True, disabled=winner is not None):
            do_redo()
            st.rerun()
    with c3:
        if st.button("🔎 Select", use_container_width=True, disabled=winner is not None):
            st.session_state.mode = "select"
            st.session_state.message = "Select a unit."
    with c4:
        if st.button("🚶 Move", use_container_width=True, disabled=winner is not None):
            st.session_state.mode = "move"
            st.session_state.message = "Choose a destination tile."
    with c5:
        if st.button("🎯 Attack", use_container_width=True, disabled=winner is not None):
            st.session_state.mode = "attack"
            st.session_state.message = "Choose a target tile."
    with c6:
        if st.button("🪵 Build Bridge", use_container_width=True, disabled=winner is not None):
            st.session_state.mode = "bridge"
            st.session_state.message = "Choose an adjacent river tile to convert into a bridge."
    with c7:
        if st.button("⏭️ End Turn", use_container_width=True, disabled=winner is not None):
            next_turn()
            # AI acts if now its turn
            if winner is None:
                if st.session_state.ai_enabled and st.session_state.turn == st.session_state.ai_side:
                    maybe_ai_response()
                    # auto-end AI turn
                    if st.session_state.move_made:
                        next_turn()
            st.rerun()

# Message + winner banner
if winner is not None:
    st.success(f"🏆 {winner} wins by **{st.session_state.victory_mode}**!")
else:
    if st.session_state.message:
        st.info(st.session_state.message)

# If it's AI's turn and it hasn't acted yet (rerun), let it act once and auto-end.
if winner is None and st.session_state.ai_enabled and st.session_state.turn == st.session_state.ai_side and not st.session_state.move_made:
    maybe_ai_response()
    if st.session_state.move_made:
        next_turn()
    st.rerun()

# Determine highlights for selection / move / attack / bridge
selected = st.session_state.selected
move_targets = set()
attack_targets = set()
bridge_targets = set()

if selected is not None:
    sr, sc = selected
    if in_bounds(n, sr, sc):
        u = board[sr][sc].unit
        if u is not None and u.owner == st.session_state.turn:
            if st.session_state.mode == "move":
                move_targets = set(legal_moves(board, sr, sc))
            elif st.session_state.mode == "attack":
                attack_targets = set(legal_attacks(board, sr, sc))
            elif st.session_state.mode == "bridge":
                bridge_targets = set(can_build_bridge(board, sr, sc))

# Board UI (grid of buttons)
st.write("")

for r in range(n):
    cols = st.columns(n, gap="small")
    for c in range(n):
        # fog filter
        visible = vis[r][c] if (st.session_state.fog_enabled and viewer in (PLAYER_A, PLAYER_B)) else True
        if viewer == "Omniscient":
            visible = True

        if not visible:
            btn_text = "❓"
        else:
            cell = board[r][c]
            ctrl_owner = control[r][c]
            label = cell_label(cell, ctrl_owner)

            marker = ""
            if selected == (r, c):
                marker = "✅"
            elif (r, c) in move_targets:
                marker = "🟩"
            elif (r, c) in attack_targets:
                marker = "🟥"
            elif (r, c) in bridge_targets:
                marker = "🟦"

            # Supply indicator dot on units (only show if visible)
            if cell.unit is not None:
                supplied = has_supply(board, control, r, c)
                sup_dot = "🟢" if supplied else "🟠"
            else:
                sup_dot = ""

            btn_text = f"{marker}{sup_dot}{label}"

        disabled = winner is not None
        clicked = cols[c].button(btn_text, key=f"cell_{r}_{c}", use_container_width=True, disabled=disabled)

        if clicked and winner is None:
            # Under fog-of-war, clicking a hidden tile acts like selecting "unknown"
            if not visible:
                st.session_state.selected = (r, c)
                st.session_state.mode = "select"
                st.session_state.message = "That tile is hidden by Fog of War."
                st.rerun()

            # If action already made this turn, inspection only
            if st.session_state.move_made:
                st.session_state.selected = (r, c)
                st.session_state.mode = "select"
                st.session_state.message = "Action already used this turn. End turn to continue."
                st.rerun()

            if st.session_state.mode == "select":
                st.session_state.selected = (r, c)
                u = board[r][c].unit
                if u is None:
                    st.session_state.message = f"Selected empty tile ({r},{c})."
                else:
                    st.session_state.message = f"Selected {u.owner} {u.kind} at ({r},{c})."
                st.rerun()

            if st.session_state.selected is None:
                st.session_state.message = "Select a unit first."
                st.rerun()

            sr, sc = st.session_state.selected
            u = board[sr][sc].unit
            if u is None or u.owner != st.session_state.turn:
                st.session_state.message = "Select one of your units first."
                st.rerun()

            if st.session_state.mode == "move":
                apply_move((sr, sc), (r, c))
                st.session_state.mode = "select"
                st.rerun()

            if st.session_state.mode == "attack":
                apply_attack((sr, sc), (r, c))
                st.session_state.mode = "select"
                st.rerun()

            if st.session_state.mode == "bridge":
                apply_bridge((sr, sc), (r, c))
                st.session_state.mode = "select"
                st.rerun()

# Bottom info panel
st.divider()
b1, b2, b3 = st.columns([1.25, 1.25, 1.5])

with b1:
    st.subheader("Legend")
    st.write("Terrain: ⬜ Plains  🌲 Forest  🌊 River  🪨 Rock  🪵 Bridge")
    st.write("Elevation: 0️⃣ low  1️⃣ hill  2️⃣ highground")
    st.write("Control tint: 🟥 controlled by Red, 🟦 controlled by Blue, none = contested/neutral")

with b2:
    st.subheader("Markers")
    st.write("✅ selected piece")
    st.write("🟩 legal move target (Move mode)")
    st.write("🟥 legal attack target (Attack mode)")
    st.write("🟦 legal bridge target (Bridge mode)")
    st.write("🟢 supplied unit, 🟠 out of supply")
    if st.session_state.fog_enabled:
        st.write("❓ hidden tile (Fog of War)")

with b3:
    st.subheader("Prototyping Notes")
    st.write("Undo/Redo stores full game state, so you can explore lines freely.")
    st.write("Fog-of-war supports hotseat play by switching **View as**.")
    st.write("Bridges add real operational strategy: opening Armor lanes + supply routes.")
    st.write("The AI uses a bounded search + evaluation and will build bridges when it improves position.")
