"""
╔══════════════════════════════════════════════════════════════╗
║        ADVANCED HANGMAN GAME - FLASK BACKEND  v3.0           ║
║        Python: ~60%  |  HTML/CSS/JS: ~40%                    ║
╚══════════════════════════════════════════════════════════════╝

Run:  python app.py
Then: Open http://localhost:5000 in Chrome
"""

import os
import json
import random
import time
from datetime import datetime
from flask import Flask, request, jsonify, session, send_from_directory, render_template

app = Flask(__name__)
app.secret_key = "hangman-secret-key-2024"

# ──────────────────────────────────────────────────────────────
# CONSTANTS & CONFIGURATION
# ──────────────────────────────────────────────────────────────
LEADERBOARD_FILE = os.path.join(os.path.dirname(__file__), "leaderboard.json")
STATS_FILE       = os.path.join(os.path.dirname(__file__), "game_stats.json")
MAX_HINTS        = 2
MAX_LEADERBOARD  = 5

DIFFICULTY_CONFIG = {
    "easy":   {"min_len": 4,  "max_len": 6,  "lives": 8,  "multiplier": 1, "label": "Easy"},
    "medium": {"min_len": 7,  "max_len": 9,  "lives": 6,  "multiplier": 2, "label": "Medium"},
    "hard":   {"min_len": 10, "max_len": 99, "lives": 5,  "multiplier": 3, "label": "Hard"},
}

WORD_CATEGORIES = {
    "Animals": [
        "elephant", "crocodile", "rhinoceros", "chimpanzee", "flamingo",
        "dolphin", "porcupine", "wolverine", "armadillo", "pelican",
        "albatross", "chameleon", "orangutan", "salamander", "narwhal",
        "platypus", "jaguar", "panther", "cheetah", "vulture",
        "hippopotamus", "mongoose", "tapir", "capybara", "meerkat",
    ],
    "Countries": [
        "afghanistan", "azerbaijan", "bangladesh", "cambodia", "zimbabwe",
        "mozambique", "madagascar", "venezuela", "switzerland", "indonesia",
        "kazakhstan", "kyrgyzstan", "liechtenstein", "luxembourg", "mauritius",
        "nicaragua", "philippines", "singapore", "tajikistan", "turkmenistan",
        "uzbekistan", "vanuatu", "argentina", "australia", "portugal",
    ],
    "Movies": [
        "inception", "interstellar", "gladiator", "braveheart", "titanic",
        "casablanca", "godfather", "schindler", "avengers", "terminator",
        "jurassic", "shawshank", "forrestgump", "fightclub", "goodfellas",
        "pulpfiction", "scarface", "apocalypse", "chinatown", "vertigo",
        "psycho", "clockwork", "spartacus", "lawrence", "unforgiven",
    ],
    "Food": [
        "baguette", "bruschetta", "croissant", "quesadilla", "tiramisu",
        "guacamole", "enchilada", "couscous", "ratatouille", "gazpacho",
        "parmigiana", "goulash", "stroganoff", "carpaccio", "prosciutto",
        "paella", "hummus", "falafel", "risotto", "carbonara",
        "bolognese", "lasagna", "chimichanga", "empanada", "baklava",
    ],
    "Tech": [
        "algorithm", "encryption", "recursion", "abstraction", "bandwidth",
        "blockchain", "cryptocurrency", "cybersecurity", "debugging",
        "deployment", "framework", "kubernetes", "microservices", "neural",
        "optimization", "parallelism", "polymorphism", "repository",
        "scalability", "virtualization", "javascript", "python",
        "typescript", "tensorflow", "database",
    ],
}


# ══════════════════════════════════════════════════════════════
#  UTILITY: JSON FILE HELPERS
# ══════════════════════════════════════════════════════════════

def load_json(filepath: str, default):
    """Load JSON file safely, returning default on any error."""
    try:
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError):
        pass
    return default


def save_json(filepath: str, data) -> bool:
    """Save data to JSON file safely."""
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


# ══════════════════════════════════════════════════════════════
#  GAME LOGIC
# ══════════════════════════════════════════════════════════════

def get_word(difficulty: str, category: str) -> tuple[str, str]:
    """
    Select a random word matching difficulty constraints.

    Args:
        difficulty: "easy" | "medium" | "hard"
        category:   Category name or "any"

    Returns:
        (word, actual_category) tuple
    """
    cfg = DIFFICULTY_CONFIG[difficulty]
    min_len, max_len = cfg["min_len"], cfg["max_len"]

    def filter_words(words):
        return [w for w in words if min_len <= len(w) <= max_len]

    # Try selected category first
    if category and category != "any" and category in WORD_CATEGORIES:
        pool = filter_words(WORD_CATEGORIES[category])
        if pool:
            return random.choice(pool), category

    # Fall back to all categories
    all_pairs = []
    for cat, words in WORD_CATEGORIES.items():
        for w in filter_words(words):
            all_pairs.append((w, cat))

    if all_pairs:
        word, cat = random.choice(all_pairs)
        return word, cat

    return "python", "Tech"


def check_win(word: str, guessed_correct: list[str]) -> bool:
    """Return True if all letters in word have been guessed."""
    return all(letter in guessed_correct for letter in word)


def use_hint(word: str, guessed_correct: list[str]) -> str | None:
    """Reveal one random unrevealed letter. Returns None if all revealed."""
    unrevealed = [l for l in word if l not in guessed_correct]
    return random.choice(unrevealed) if unrevealed else None


def calculate_score(remaining_lives: int, difficulty: str,
                    hints_used: int, elapsed: float) -> int:
    """
    Calculate score for a won game.

    Formula:
        base       = remaining_lives × multiplier × 10
        hint_pen   = hints_used × 10
        time_bonus = max(0, 30 - elapsed // 2)   [decays over ~60 s]
        score      = max(0, base - hint_pen + time_bonus)
    """
    multiplier   = DIFFICULTY_CONFIG[difficulty]["multiplier"]
    base         = remaining_lives * multiplier * 10
    hint_penalty = hints_used * 10
    time_bonus   = max(0, 30 - int(elapsed // 2))
    return max(0, base - hint_penalty + time_bonus)


def format_time(seconds: float) -> str:
    """Convert seconds to mm:ss string."""
    mins, secs = divmod(int(seconds), 60)
    return f"{mins:02d}:{secs:02d}"


# ══════════════════════════════════════════════════════════════
#  LEADERBOARD
# ══════════════════════════════════════════════════════════════

def load_leaderboard() -> list[dict]:
    """Load leaderboard from disk."""
    return load_json(LEADERBOARD_FILE, [])


def save_to_leaderboard(player: str, score: int, difficulty: str,
                         word: str, elapsed: float) -> int:
    """
    Insert entry, keep top MAX_LEADERBOARD scores.

    Returns:
        1-based rank of the entry, or 0 if outside top N.
    """
    board = load_leaderboard()
    entry = {
        "player":     player,
        "score":      score,
        "difficulty": DIFFICULTY_CONFIG[difficulty]["label"],
        "word":       word,
        "time":       format_time(elapsed),
        "date":       datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    board.append(entry)
    board.sort(key=lambda x: x["score"], reverse=True)
    board = board[:MAX_LEADERBOARD]
    save_json(LEADERBOARD_FILE, board)

    for idx, e in enumerate(board):
        if (e["player"] == player and e["score"] == score
                and e["date"] == entry["date"]):
            return idx + 1
    return 0


# ══════════════════════════════════════════════════════════════
#  STATISTICS
# ══════════════════════════════════════════════════════════════

def _default_stats() -> dict:
    return {
        "total_games": 0,
        "wins": 0,
        "losses": 0,
        "total_time": 0.0,
        "by_difficulty": {
            "easy":   {"games": 0, "wins": 0},
            "medium": {"games": 0, "wins": 0},
            "hard":   {"games": 0, "wins": 0},
        },
    }


def load_stats() -> dict:
    """Load cumulative statistics from disk."""
    default = _default_stats()
    loaded  = load_json(STATS_FILE, {})
    # Merge loaded values into default (handles missing keys gracefully)
    for key in default:
        if key in loaded:
            if isinstance(default[key], dict):
                default[key].update(loaded[key])
            else:
                default[key] = loaded[key]
    return default


def update_stats(difficulty: str, won: bool, elapsed: float) -> dict:
    """
    Update and persist cumulative game statistics.

    Args:
        difficulty: "easy" | "medium" | "hard"
        won:        True if player won.
        elapsed:    Game duration in seconds.

    Returns:
        Updated stats dict.
    """
    stats = load_stats()
    stats["total_games"]                           += 1
    stats["total_time"]                            += elapsed
    stats["by_difficulty"][difficulty]["games"]    += 1

    if won:
        stats["wins"] += 1
        stats["by_difficulty"][difficulty]["wins"] += 1
    else:
        stats["losses"] += 1

    save_json(STATS_FILE, stats)
    return stats


# ══════════════════════════════════════════════════════════════
#  FLASK ROUTES — SERVE FRONTEND
# ══════════════════════════════════════════════════════════════

@app.route("/")
def index():
    """Serve the main HTML game page."""
    return send_from_directory("templates", "index.html")


# ══════════════════════════════════════════════════════════════
#  FLASK ROUTES — GAME API
# ══════════════════════════════════════════════════════════════

@app.route("/api/start", methods=["POST"])
def api_start():
    """
    Start a new game session.

    Request JSON:
        { "player": str, "difficulty": str, "category": str }

    Response JSON:
        { "word_length": int, "lives": int, "category": str,
          "difficulty": str, "hints_left": int }
    """
    data       = request.get_json(force=True)
    player     = str(data.get("player", "Player"))[:20].strip() or "Player"
    difficulty = data.get("difficulty", "easy")
    category   = data.get("category", "any")

    if difficulty not in DIFFICULTY_CONFIG:
        return jsonify({"error": "Invalid difficulty"}), 400

    word, actual_cat = get_word(difficulty, category)
    cfg              = DIFFICULTY_CONFIG[difficulty]

    # Store game state in server-side session
    session["game"] = {
        "word":            word,
        "category":        actual_cat,
        "difficulty":      difficulty,
        "player":          player,
        "guessed_correct": [],
        "guessed_wrong":   [],
        "hints_left":      MAX_HINTS,
        "hints_used":      0,
        "start_time":      time.time(),
        "finished":        False,
        "won":             False,
    }

    return jsonify({
        "word_length": len(word),
        "lives":       cfg["lives"],
        "category":    actual_cat,
        "difficulty":  difficulty,
        "hints_left":  MAX_HINTS,
    })


@app.route("/api/state", methods=["GET"])
def api_state():
    """
    Return current (sanitised) game state — word is never revealed.

    Response JSON:
        Full state dict without the raw word (replaced by revealed_letters list).
    """
    game = session.get("game")
    if not game:
        return jsonify({"error": "No active game"}), 404

    cfg        = DIFFICULTY_CONFIG[game["difficulty"]]
    wrong_cnt  = len(game["guessed_wrong"])
    lives_left = cfg["lives"] - wrong_cnt
    elapsed    = time.time() - game["start_time"]

    revealed = [
        (l if l in game["guessed_correct"] else "_")
        for l in game["word"]
    ]

    return jsonify({
        "revealed":        revealed,
        "word_length":     len(game["word"]),
        "guessed_correct": sorted(game["guessed_correct"]),
        "guessed_wrong":   sorted(game["guessed_wrong"]),
        "lives_left":      lives_left,
        "max_lives":       cfg["lives"],
        "hints_left":      game["hints_left"],
        "category":        game["category"],
        "difficulty":      game["difficulty"],
        "elapsed":         int(elapsed),
        "finished":        game["finished"],
        "won":             game.get("won", False),
        "score":           game.get("score", 0),
    })


@app.route("/api/guess", methods=["POST"])
def api_guess():
    """
    Submit a letter guess.

    Request JSON:
        { "letter": str }

    Response JSON:
        { "correct": bool, "letter": str, "revealed": list[str],
          "lives_left": int, "finished": bool, "won": bool, "score": int,
          "message": str }
    """
    game = session.get("game")
    if not game:
        return jsonify({"error": "No active game"}), 404
    if game["finished"]:
        return jsonify({"error": "Game already finished"}), 400

    data   = request.get_json(force=True)
    letter = str(data.get("letter", "")).strip().lower()

    # ── Validation ───────────────────────────────────────────
    if not letter or len(letter) != 1 or not letter.isalpha():
        return jsonify({"error": "Invalid letter. Send a single a-z character."}), 400

    all_guessed = set(game["guessed_correct"]) | set(game["guessed_wrong"])
    if letter in all_guessed:
        return jsonify({"error": f"'{letter.upper()}' already guessed."}), 400

    # ── Process guess ─────────────────────────────────────────
    word    = game["word"]
    correct = letter in word
    cfg     = DIFFICULTY_CONFIG[game["difficulty"]]

    if correct:
        game["guessed_correct"].append(letter)
        message = f"✅ '{letter.upper()}' is in the word!"
    else:
        game["guessed_wrong"].append(letter)
        remaining = cfg["lives"] - len(game["guessed_wrong"])
        message = f"❌ '{letter.upper()}' is not in the word. {remaining} {'life' if remaining == 1 else 'lives'} left."

    # ── Check end conditions ──────────────────────────────────
    lives_left = cfg["lives"] - len(game["guessed_wrong"])
    won        = check_win(word, game["guessed_correct"])
    game_over  = won or lives_left <= 0
    score      = 0

    if game_over:
        elapsed = time.time() - game["start_time"]
        game["finished"] = True
        game["won"]      = won
        if won:
            score = calculate_score(lives_left, game["difficulty"],
                                    game["hints_used"], elapsed)
            game["score"] = score
            save_to_leaderboard(game["player"], score,
                                 game["difficulty"], word, elapsed)
        update_stats(game["difficulty"], won, elapsed)
        if not won:
            # Reveal the word on loss
            game["guessed_correct"] = list(set(word))

    revealed = [
        (l if l in game["guessed_correct"] else "_")
        for l in word
    ]

    session["game"] = game   # persist updated state

    return jsonify({
        "correct":    correct,
        "letter":     letter,
        "revealed":   revealed,
        "lives_left": lives_left,
        "finished":   game["finished"],
        "won":        game["won"],
        "score":      score,
        "message":    message,
        "word":       word if game_over else None,
    })


@app.route("/api/hint", methods=["POST"])
def api_hint():
    """
    Use one hint to reveal a random unrevealed letter.

    Response JSON:
        { "letter": str, "revealed": list[str], "hints_left": int }
    """
    game = session.get("game")
    if not game:
        return jsonify({"error": "No active game"}), 404
    if game["finished"]:
        return jsonify({"error": "Game already finished"}), 400
    if game["hints_left"] <= 0:
        return jsonify({"error": "No hints remaining!"}), 400

    letter = use_hint(game["word"], game["guessed_correct"])
    if not letter:
        return jsonify({"error": "All letters already revealed!"}), 400

    game["guessed_correct"].append(letter)
    game["hints_left"] -= 1
    game["hints_used"]  += 1

    revealed = [
        (l if l in game["guessed_correct"] else "_")
        for l in game["word"]
    ]

    # Check if hint completed the word
    won = check_win(game["word"], game["guessed_correct"])
    if won:
        elapsed = time.time() - game["start_time"]
        cfg     = DIFFICULTY_CONFIG[game["difficulty"]]
        lives_left = cfg["lives"] - len(game["guessed_wrong"])
        score = calculate_score(lives_left, game["difficulty"],
                                 game["hints_used"], elapsed)
        game["finished"] = True
        game["won"]      = True
        game["score"]    = score
        save_to_leaderboard(game["player"], score,
                             game["difficulty"], game["word"], elapsed)
        update_stats(game["difficulty"], True, elapsed)

    session["game"] = game

    return jsonify({
        "letter":     letter,
        "revealed":   revealed,
        "hints_left": game["hints_left"],
        "finished":   game["finished"],
        "won":        game.get("won", False),
        "score":      game.get("score", 0),
    })


# ══════════════════════════════════════════════════════════════
#  FLASK ROUTES — LEADERBOARD & STATS API
# ══════════════════════════════════════════════════════════════

@app.route("/api/leaderboard", methods=["GET"])
def api_leaderboard():
    """Return the current leaderboard (top 5)."""
    return jsonify(load_leaderboard())


@app.route("/api/stats", methods=["GET"])
def api_stats():
    """Return cumulative game statistics."""
    stats   = load_stats()
    total   = stats["total_games"]
    wins    = stats["wins"]
    win_pct = round(wins / total * 100, 1) if total > 0 else 0.0
    avg_sec = int(stats["total_time"] / total) if total > 0 else 0

    return jsonify({
        **stats,
        "win_pct":  win_pct,
        "avg_time": format_time(avg_sec),
    })


@app.route("/api/quit", methods=["POST"])
def api_quit():
    """Quit the current game without saving a score."""
    game = session.get("game")
    word = game["word"] if game else None
    session.pop("game", None)
    return jsonify({"word": word})


# ══════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "="*62)
    print("  ADVANCED HANGMAN GAME v3.0  |  Flask Backend")
    print("="*62)
    print("  Python : ~60%   |   HTML/CSS/JS : ~40%")
    print("  Server : http://localhost:5000")
    print("  Open the link above in Chrome to play!")
    print("="*62 + "\n")
    app.run(debug=False, port=5000, host="0.0.0.0")
