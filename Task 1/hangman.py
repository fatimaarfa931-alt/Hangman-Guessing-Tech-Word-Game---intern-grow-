"""
╔══════════════════════════════════════════════════════════════╗
║          ADVANCED INTERACTIVE HANGMAN GAME v2.0              ║
║          Professional Python Console Game                     ║
╚══════════════════════════════════════════════════════════════╝

Features:
  - Multiple difficulty levels (Easy / Medium / Hard)
  - Word categories (Animals, Countries, Movies, Food, Tech)
  - Hints system (2 hints per game)
  - Leaderboard with JSON persistence
  - Color-coded console output
  - ASCII Hangman art (7 stages)
  - Score calculation with difficulty multipliers
  - Game statistics tracking
  - API word fetching with local fallback
"""

import os
import sys
import json
import time
import random
import string
import urllib.request
import urllib.error
from datetime import datetime
from typing import Optional

# Force UTF-8 output on Windows to support box-drawing chars
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except AttributeError:
        pass


# ──────────────────────────────────────────────────────────────
# ANSI COLOR CODES  (graceful fallback on Windows without color)
# ──────────────────────────────────────────────────────────────
def _supports_color() -> bool:
    """Check whether the terminal supports ANSI color codes."""
    if sys.platform == "win32":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32          # type: ignore[attr-defined]
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
            return True
        except Exception:
            return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


_COLOR = _supports_color()

class C:
    """ANSI escape codes for styled console output."""
    RESET   = "\033[0m"   if _COLOR else ""
    BOLD    = "\033[1m"   if _COLOR else ""
    DIM     = "\033[2m"   if _COLOR else ""
    RED     = "\033[91m"  if _COLOR else ""
    GREEN   = "\033[92m"  if _COLOR else ""
    YELLOW  = "\033[93m"  if _COLOR else ""
    BLUE    = "\033[94m"  if _COLOR else ""
    MAGENTA = "\033[95m"  if _COLOR else ""
    CYAN    = "\033[96m"  if _COLOR else ""
    WHITE   = "\033[97m"  if _COLOR else ""
    BG_DARK = "\033[40m"  if _COLOR else ""


# ──────────────────────────────────────────────────────────────
# ASCII HANGMAN STAGES  (0 = no mistakes … 6 = dead)
# ──────────────────────────────────────────────────────────────
HANGMAN_STAGES = [
    # Stage 0 – pristine gallows
    r"""
   ┌──────┐
   │      │
   │
   │
   │
   │
═══╧══════╧═══""",

    # Stage 1 – head appears
    r"""
   ┌──────┐
   │      │
   │      O
   │
   │
   │
═══╧══════╧═══""",

    # Stage 2 – torso
    r"""
   ┌──────┐
   │      │
   │      O
   │      │
   │
   │
═══╧══════╧═══""",

    # Stage 3 – left arm
    r"""
   ┌──────┐
   │      │
   │      O
   │     /│
   │
   │
═══╧══════╧═══""",

    # Stage 4 – both arms
    r"""
   ┌──────┐
   │      │
   │      O
   │     /│\
   │
   │
═══╧══════╧═══""",

    # Stage 5 – left leg
    r"""
   ┌──────┐
   │      │
   │      O
   │     /│\
   │     /
   │
═══╧══════╧═══""",

    # Stage 6 – fully hanged (game over)
    r"""
   ┌──────┐
   │      │
   │      O
   │     /│\
   │     / \
   │
═══╧══════╧═══""",
]


# ──────────────────────────────────────────────────────────────
# BUILT-IN WORD CATEGORIES  (fallback when API is unavailable)
# ──────────────────────────────────────────────────────────────
WORD_CATEGORIES: dict[str, list[str]] = {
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
        "mozambique", "nicaragua", "philippines", "singapore", "tajikistan",
        "turkmenistan", "uzbekistan", "vanuatu", "argentina", "australia",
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
        "typescript", "tensorflow", "kubernetes",
    ],
}

# Difficulty configuration
DIFFICULTY_CONFIG: dict[str, dict] = {
    "easy":   {"min_len": 4,  "max_len": 6,  "lives": 8,  "multiplier": 1, "label": "Easy"},
    "medium": {"min_len": 7,  "max_len": 9,  "lives": 6,  "multiplier": 2, "label": "Medium"},
    "hard":   {"min_len": 10, "max_len": 99, "lives": 5,  "multiplier": 3, "label": "Hard"},
}

LEADERBOARD_FILE = "leaderboard.json"
STATS_FILE       = "game_stats.json"
MAX_HINTS        = 2
MAX_LEADERBOARD  = 5
API_URL          = "https://random-word-api.herokuapp.com/all"


# ══════════════════════════════════════════════════════════════
#  UTILITY HELPERS
# ══════════════════════════════════════════════════════════════

def clear_screen() -> None:
    """Clear the terminal screen cross-platform."""
    os.system("cls" if sys.platform == "win32" else "clear")


def print_banner() -> None:
    """Print the decorative game banner."""
    banner = f"""
{C.CYAN}{C.BOLD}
+==============================================================+
|                                                              |
|       ***  ADVANCED INTERACTIVE HANGMAN GAME  ***            |
|                      Version 2.0                             |
|                                                              |
+==============================================================+
{C.RESET}"""
    print(banner)


def print_separator(char: str = "─", width: int = 64) -> None:
    """Print a styled horizontal separator."""
    print(f"{C.DIM}{char * width}{C.RESET}")


def format_time(seconds: float) -> str:
    """Convert seconds to mm:ss string."""
    mins, secs = divmod(int(seconds), 60)
    return f"{mins:02d}:{secs:02d}"


# ══════════════════════════════════════════════════════════════
#  WORD FETCHING
# ══════════════════════════════════════════════════════════════

def fetch_words_from_api(timeout: int = 5) -> list[str]:
    """
    Fetch the full word list from the random-word API.

    Returns:
        list[str]: Fetched words, or empty list on failure.
    """
    try:
        req = urllib.request.Request(
            API_URL,
            headers={"User-Agent": "HangmanGame/2.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            words: list[str] = json.loads(raw)
            # Keep only alphabetic words
            return [w.lower() for w in words if w.isalpha()]
    except (urllib.error.URLError, json.JSONDecodeError, Exception):
        return []


def get_word(difficulty: str, category: Optional[str], api_words: list[str]) -> tuple[str, str]:
    """
    Select a random word matching the difficulty and category.

    Args:
        difficulty: "easy" | "medium" | "hard"
        category:   Category name or None (any category)
        api_words:  Words fetched from API (may be empty)

    Returns:
        (word, source_category) tuple
    """
    cfg = DIFFICULTY_CONFIG[difficulty]
    min_len, max_len = cfg["min_len"], cfg["max_len"]

    # ── Try category-specific built-in words first ──────────
    if category and category in WORD_CATEGORIES:
        pool = [
            w for w in WORD_CATEGORIES[category]
            if min_len <= len(w) <= max_len
        ]
        if pool:
            return random.choice(pool), category

    # ── Try API words filtered by length ────────────────────
    if api_words:
        pool = [w for w in api_words if min_len <= len(w) <= max_len]
        if pool:
            return random.choice(pool), "API"

    # ── Fallback: any built-in word matching length ──────────
    all_words: list[tuple[str, str]] = []
    for cat, words in WORD_CATEGORIES.items():
        for w in words:
            if min_len <= len(w) <= max_len:
                all_words.append((w, cat))

    if all_words:
        word, cat = random.choice(all_words)
        return word, cat

    # Last resort: return a fixed word to avoid crashing
    return "python", "Tech"


# ══════════════════════════════════════════════════════════════
#  DISPLAY FUNCTIONS
# ══════════════════════════════════════════════════════════════

def display_hangman(wrong_count: int) -> None:
    """
    Render the ASCII hangman at the given stage.

    Args:
        wrong_count: Number of wrong guesses (0-6).
    """
    stage_idx = min(wrong_count, len(HANGMAN_STAGES) - 1)
    stage = HANGMAN_STAGES[stage_idx]

    if wrong_count == 0:
        color = C.GREEN
    elif wrong_count <= 2:
        color = C.YELLOW
    elif wrong_count <= 4:
        color = C.MAGENTA
    else:
        color = C.RED

    print(f"{color}{stage}{C.RESET}")


def display_word_progress(word: str, guessed_letters: set[str]) -> str:
    """
    Build and display the word progress line.

    Args:
        word:             The secret word.
        guessed_letters:  Set of correctly guessed letters.

    Returns:
        str: Formatted progress string like [ W _ R _ ]
    """
    parts = []
    for letter in word:
        if letter in guessed_letters:
            parts.append(f"{C.GREEN}{C.BOLD}{letter.upper()}{C.RESET}")
        else:
            parts.append(f"{C.WHITE}_")
    progress = "  ".join(parts)
    line = f"  [ {progress}{C.WHITE} ]"
    print(f"\n{C.BOLD}  Word:{C.RESET}  {line}\n")
    return line


def display_guessed_letters(correct: set[str], wrong: set[str]) -> None:
    """
    Display correctly and incorrectly guessed letters with colours.

    Args:
        correct: Set of correct guesses.
        wrong:   Set of wrong guesses.
    """
    correct_str = "  ".join(
        f"{C.GREEN}{C.BOLD}{l.upper()}{C.RESET}" for l in sorted(correct)
    ) or f"{C.DIM}none{C.RESET}"

    wrong_str = "  ".join(
        f"{C.RED}{C.BOLD}{l.upper()}{C.RESET}" for l in sorted(wrong)
    ) or f"{C.DIM}none{C.RESET}"

    print(f"  {C.GREEN}[OK] Correct:{C.RESET}  {correct_str}")
    print(f"  {C.RED}[X]  Wrong:{C.RESET}    {wrong_str}")


def display_board(
    word: str,
    guessed_correct: set[str],
    guessed_wrong: set[str],
    max_lives: int,
    hints_left: int,
    category: str,
    difficulty: str,
    elapsed: float,
) -> None:
    """
    Render the full game board including hangman art, word progress,
    guessed letters, lives remaining, and hints.

    Args:
        word:             The secret word.
        guessed_correct:  Correctly guessed letters.
        guessed_wrong:    Incorrectly guessed letters.
        max_lives:        Maximum allowed wrong guesses.
        hints_left:       Number of hints still available.
        category:         Word category label.
        difficulty:       Difficulty key.
        elapsed:          Seconds elapsed since game start.
    """
    clear_screen()
    print_banner()

    wrong_count = len(guessed_wrong)
    lives_left  = max_lives - wrong_count
    diff_label  = DIFFICULTY_CONFIG[difficulty]["label"]

    # ── Header info row ──────────────────────────────────────
    print(
        f"  {C.CYAN}Difficulty:{C.RESET} {C.BOLD}{diff_label}{C.RESET}  │  "
        f"  {C.CYAN}Category:{C.RESET}  {C.BOLD}{category}{C.RESET}  │  "
        f"  {C.CYAN}Time:{C.RESET}  {C.BOLD}{format_time(elapsed)}{C.RESET}"
    )
    print_separator()

    # ── Hangman art ──────────────────────────────────────────
    display_hangman(wrong_count)
    print_separator()

    # ── Word progress ────────────────────────────────────────
    display_word_progress(word, guessed_correct)

    # ── Guess history ────────────────────────────────────────
    display_guessed_letters(guessed_correct, guessed_wrong)
    print()

    # ── Lives / Hints ────────────────────────────────────────
    hearts = (f"{C.RED}[+]{C.RESET} " * lives_left).strip()
    empty  = (f"{C.DIM}[-]{C.RESET} " * wrong_count).strip()
    print(f"  {C.CYAN}Lives:{C.RESET}  {hearts}  {empty}")

    hint_disp = (
        f"{C.YELLOW}[HINT] x{hints_left}{C.RESET}"
        if hints_left > 0
        else f"{C.DIM}No hints left{C.RESET}"
    )
    print(f"  {C.CYAN}Hints:{C.RESET}  {hint_disp}  "
          f"{C.DIM}(type 'hint' to use one){C.RESET}")
    print_separator()


# ══════════════════════════════════════════════════════════════
#  INPUT & VALIDATION
# ══════════════════════════════════════════════════════════════

def get_player_name() -> str:
    """Prompt for and return the player's name (non-empty)."""
    while True:
        name = input(f"\n  {C.CYAN}Enter your name:{C.RESET} ").strip()
        if name:
            return name[:20]   # cap at 20 chars
        print(f"  {C.RED}Name cannot be empty. Please try again.{C.RESET}")


def validate_guess(
    raw_input: str,
    guessed_correct: set[str],
    guessed_wrong: set[str],
) -> tuple[Optional[str], str]:
    """
    Validate the player's input.

    Args:
        raw_input:        Raw string from input().
        guessed_correct:  Previously correct guesses.
        guessed_wrong:    Previously wrong guesses.

    Returns:
        (letter_or_None, error_message)
        If valid, returns (letter, "").
        If invalid, returns (None, reason).
    """
    guess = raw_input.strip().lower()

    if not guess:
        return None, "Input cannot be empty."
    if guess == "hint":
        return "hint", ""
    if guess == "quit":
        return "quit", ""
    if len(guess) != 1:
        return None, "Please enter a single letter (or 'hint' / 'quit')."
    if guess not in string.ascii_lowercase:
        return None, f"'{guess.upper()}' is not a valid letter. Letters only, please."
    all_guessed = guessed_correct | guessed_wrong
    if guess in all_guessed:
        return None, f"You already guessed '{guess.upper()}'. Try a different letter."

    return guess, ""


# ══════════════════════════════════════════════════════════════
#  GAME LOGIC
# ══════════════════════════════════════════════════════════════

def check_win(word: str, guessed_correct: set[str]) -> bool:
    """
    Determine whether the player has guessed all letters.

    Args:
        word:            The secret word.
        guessed_correct: Set of correctly guessed letters.

    Returns:
        True if every letter in word has been guessed.
    """
    return all(letter in guessed_correct for letter in word)


def use_hint(word: str, guessed_correct: set[str]) -> Optional[str]:
    """
    Reveal one random unrevealed letter as a hint.

    Args:
        word:            The secret word.
        guessed_correct: Set of correctly guessed letters.

    Returns:
        The revealed letter, or None if all letters are already known.
    """
    unrevealed = [l for l in word if l not in guessed_correct]
    if not unrevealed:
        return None
    return random.choice(unrevealed)


def calculate_score(
    remaining_lives: int,
    difficulty: str,
    hints_used: int,
    elapsed: float,
) -> int:
    """
    Calculate the player's score for a won game.

    Formula: (remaining_lives * difficulty_multiplier * 10)
             - (hints_used * 10)
             + time_bonus (up to 30 pts for finishing in < 60s)

    Args:
        remaining_lives: Lives left at game end.
        difficulty:      "easy" | "medium" | "hard"
        hints_used:      Number of hints consumed.
        elapsed:         Seconds taken to win.

    Returns:
        Computed integer score (minimum 0).
    """
    multiplier  = DIFFICULTY_CONFIG[difficulty]["multiplier"]
    base        = remaining_lives * multiplier * 10
    hint_penalty = hints_used * 10
    time_bonus  = max(0, 30 - int(elapsed // 2))   # bonus decays over time
    return max(0, base - hint_penalty + time_bonus)


# ══════════════════════════════════════════════════════════════
#  LEADERBOARD & STATISTICS
# ══════════════════════════════════════════════════════════════

def load_json_file(filepath: str, default) -> any:
    """
    Safely load a JSON file.

    Args:
        filepath: Path to JSON file.
        default:  Value to return if file missing or corrupt.

    Returns:
        Parsed JSON data or default.
    """
    try:
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError):
        pass
    return default


def save_json_file(filepath: str, data: any) -> bool:
    """
    Safely write data to a JSON file.

    Args:
        filepath: Path to JSON file.
        data:     Serialisable Python object.

    Returns:
        True on success, False on failure.
    """
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


def load_leaderboard() -> list[dict]:
    """Load the top-scores leaderboard from disk."""
    return load_json_file(LEADERBOARD_FILE, [])


def save_to_leaderboard(
    player: str,
    score: int,
    difficulty: str,
    word: str,
    elapsed: float,
) -> int:
    """
    Insert a score entry into the leaderboard, keep top N.

    Args:
        player:     Player name.
        score:      Calculated score.
        difficulty: Difficulty key.
        word:       The word that was guessed.
        elapsed:    Game duration in seconds.

    Returns:
        The player's rank (1-based), or 0 if not in top N.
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
    save_json_file(LEADERBOARD_FILE, board)

    # Find rank
    for idx, e in enumerate(board):
        if e["player"] == player and e["score"] == score and e["date"] == entry["date"]:
            return idx + 1
    return 0


def display_leaderboard() -> None:
    """Print the current leaderboard table to the console."""
    board = load_leaderboard()
    print(f"\n{C.YELLOW}{C.BOLD}  *** TOP {MAX_LEADERBOARD} LEADERBOARD ***{C.RESET}\n")
    print_separator()

    if not board:
        print(f"  {C.DIM}No scores yet - be the first to play!{C.RESET}")
    else:
        header = f"  {'Rank':<6}{'Player':<18}{'Score':<8}{'Difficulty':<12}{'Word':<16}{'Time':<8}{'Date'}"
        print(f"{C.CYAN}{header}{C.RESET}")
        print_separator("-")
        medals = ["  #1.", "  #2.", "  #3.", "  #4.", "  #5."]
        for i, entry in enumerate(board):
            medal = medals[i] if i < len(medals) else f"  {i+1}."
            row = (
                f"{medal:<6}"
                f"{entry['player']:<18}"
                f"{C.YELLOW}{entry['score']:<8}{C.RESET}"
                f"{entry['difficulty']:<12}"
                f"{entry['word']:<16}"
                f"{entry['time']:<8}"
                f"{C.DIM}{entry['date']}{C.RESET}"
            )
            print(row)

    print_separator()


# ──────────────────────────────────────────────────────────────
#  GAME STATISTICS
# ──────────────────────────────────────────────────────────────

def load_stats() -> dict:
    """Load cumulative game statistics from disk."""
    default = {
        "total_games": 0,
        "wins":        0,
        "losses":      0,
        "total_time":  0.0,
        "by_difficulty": {
            "easy":   {"games": 0, "wins": 0},
            "medium": {"games": 0, "wins": 0},
            "hard":   {"games": 0, "wins": 0},
        },
    }
    return load_json_file(STATS_FILE, default)


def update_stats(difficulty: str, won: bool, elapsed: float) -> dict:
    """
    Update and persist game statistics.

    Args:
        difficulty: "easy" | "medium" | "hard"
        won:        True if the player won.
        elapsed:    Duration of the game in seconds.

    Returns:
        Updated stats dict.
    """
    stats = load_stats()
    stats["total_games"]              += 1
    stats["total_time"]               += elapsed
    stats["by_difficulty"][difficulty]["games"] += 1

    if won:
        stats["wins"] += 1
        stats["by_difficulty"][difficulty]["wins"] += 1
    else:
        stats["losses"] += 1

    save_json_file(STATS_FILE, stats)
    return stats


def display_stats() -> None:
    """Print lifetime game statistics."""
    stats = load_stats()
    total = stats["total_games"]
    wins  = stats["wins"]
    losses = stats["losses"]
    win_pct = (wins / total * 100) if total > 0 else 0.0
    avg_time = format_time(stats["total_time"] / total) if total > 0 else "00:00"

    print(f"\n{C.CYAN}{C.BOLD}  [STATS]  YOUR STATISTICS{C.RESET}\n")
    print_separator()
    print(f"  Total Games Played : {C.WHITE}{C.BOLD}{total}{C.RESET}")
    print(f"  Wins               : {C.GREEN}{C.BOLD}{wins}{C.RESET}")
    print(f"  Losses             : {C.RED}{C.BOLD}{losses}{C.RESET}")
    print(f"  Win Percentage     : {C.YELLOW}{C.BOLD}{win_pct:.1f}%{C.RESET}")
    print(f"  Average Game Time  : {C.CYAN}{avg_time}{C.RESET}")
    print()
    print(f"  {'Difficulty':<12} {'Games':<8} {'Wins':<8} {'Win %'}")
    print_separator("·")
    for diff, cfg in DIFFICULTY_CONFIG.items():
        bd     = stats["by_difficulty"].get(diff, {"games": 0, "wins": 0})
        g, w   = bd["games"], bd["wins"]
        pct    = (w / g * 100) if g > 0 else 0.0
        label  = cfg["label"]
        print(f"  {label:<12} {g:<8} {w:<8} {pct:.1f}%")
    print_separator()


# ══════════════════════════════════════════════════════════════
#  MENUS
# ══════════════════════════════════════════════════════════════

def select_difficulty() -> str:
    """
    Display the difficulty menu and return the chosen key.

    Returns:
        "easy" | "medium" | "hard"
    """
    print(f"\n{C.CYAN}{C.BOLD}  SELECT DIFFICULTY:{C.RESET}\n")
    options = [
        ("1", "easy",   "4–6  letter words", "8 lives", "×1 score"),
        ("2", "medium", "7–9  letter words", "6 lives", "×2 score"),
        ("3", "hard",   "10+  letter words", "5 lives", "×3 score"),
    ]
    for num, key, length, lives, score in options:
        label = DIFFICULTY_CONFIG[key]["label"]
        print(
            f"  [{C.YELLOW}{num}{C.RESET}] {C.BOLD}{label:<8}{C.RESET}  "
            f"{C.DIM}{length}  │  {lives}  │  {score}{C.RESET}"
        )

    key_map = {"1": "easy", "2": "medium", "3": "hard",
               "e": "easy", "m": "medium", "h": "hard",
               "easy": "easy", "medium": "medium", "hard": "hard"}

    while True:
        choice = input(f"\n  {C.CYAN}Your choice (1/2/3 or e/m/h):{C.RESET} ").strip().lower()
        if choice in key_map:
            return key_map[choice]
        print(f"  {C.RED}Invalid choice. Enter 1, 2, or 3.{C.RESET}")


def select_category() -> Optional[str]:
    """
    Display the category menu and return the chosen category or None.

    Returns:
        Category name string, or None for "Any".
    """
    print(f"\n{C.CYAN}{C.BOLD}  SELECT CATEGORY:{C.RESET}\n")
    cats = list(WORD_CATEGORIES.keys())
    print(f"  [{C.YELLOW}0{C.RESET}] {C.BOLD}Any Category{C.RESET}  {C.DIM}(random){C.RESET}")
    for i, cat in enumerate(cats, 1):
        count = len(WORD_CATEGORIES[cat])
        print(f"  [{C.YELLOW}{i}{C.RESET}] {C.BOLD}{cat:<14}{C.RESET}  "
              f"{C.DIM}{count} words{C.RESET}")

    while True:
        choice = input(f"\n  {C.CYAN}Your choice (0-{len(cats)}):{C.RESET} ").strip()
        if choice == "0":
            return None
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(cats):
                return cats[idx]
        except ValueError:
            pass
        # Also allow typing category name
        for cat in cats:
            if choice.lower() == cat.lower():
                return cat
        print(f"  {C.RED}Invalid choice. Enter a number from 0 to {len(cats)}.{C.RESET}")


def main_menu(player_name: str) -> str:
    """
    Display the main menu and return the user's choice.

    Args:
        player_name: Current player's name.

    Returns:
        One of: "play", "leaderboard", "stats", "quit"
    """
    clear_screen()
    print_banner()
    print(f"  {C.CYAN}Welcome,{C.RESET} {C.BOLD}{C.YELLOW}{player_name}{C.RESET}!\n")
    print_separator()

    options = [
        ("1", "play",        "[>] Play New Game"),
        ("2", "leaderboard", "[*] View Leaderboard"),
        ("3", "stats",       "[=] View My Statistics"),
        ("4", "quit",        "[X] Quit"),
    ]
    for num, _, label in options:
        print(f"  [{C.YELLOW}{num}{C.RESET}] {C.BOLD}{label}{C.RESET}")

    print_separator()
    key_map = {"1": "play", "2": "leaderboard", "3": "stats", "4": "quit",
               "p": "play", "l": "leaderboard", "s": "stats", "q": "quit"}

    while True:
        choice = input(f"\n  {C.CYAN}Choose an option:{C.RESET} ").strip().lower()
        if choice in key_map:
            return key_map[choice]
        print(f"  {C.RED}Invalid choice.{C.RESET}")


# ══════════════════════════════════════════════════════════════
#  CORE GAME LOOP
# ══════════════════════════════════════════════════════════════

def play_game(player_name: str, api_words: list[str]) -> None:
    """
    Run a single complete game session.

    Args:
        player_name: The player's name.
        api_words:   Words fetched from API (may be empty list).
    """
    clear_screen()
    print_banner()

    # ── Difficulty & category selection ──────────────────────
    difficulty = select_difficulty()
    category   = select_category()

    cfg       = DIFFICULTY_CONFIG[difficulty]
    max_lives = cfg["lives"]

    # ── Pick a word ──────────────────────────────────────────
    word, actual_category = get_word(difficulty, category, api_words)
    display_category = actual_category if actual_category != "API" else (category or "Random")

    # ── Initialise game state ────────────────────────────────
    guessed_correct: set[str] = set()
    guessed_wrong:   set[str] = set()
    hints_left    = MAX_HINTS
    hints_used    = 0
    start_time    = time.time()
    won           = False

    # ── Main game loop ───────────────────────────────────────
    while True:
        elapsed     = time.time() - start_time
        wrong_count = len(guessed_wrong)
        lives_left  = max_lives - wrong_count

        # Render board
        display_board(
            word, guessed_correct, guessed_wrong,
            max_lives, hints_left,
            display_category, difficulty, elapsed,
        )

        # ── Check terminal conditions ────────────────────────
        if check_win(word, guessed_correct):
            won = True
            break
        if lives_left <= 0:
            won = False
            break

        # ── Get player input ─────────────────────────────────
        prompt = f"  {C.CYAN}Guess a letter{C.RESET} (or 'hint' / 'quit'): "
        try:
            raw = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print(f"\n  {C.YELLOW}Game interrupted. Goodbye!{C.RESET}")
            sys.exit(0)

        guess, error = validate_guess(raw, guessed_correct, guessed_wrong)

        # ── Handle special commands ──────────────────────────
        if guess == "quit":
            print(f"\n  {C.YELLOW}You quit. The word was: "
                  f"{C.BOLD}{C.RED}{word.upper()}{C.RESET}")
            time.sleep(2)
            return

        if guess == "hint":
            if hints_left <= 0:
                print(f"  {C.RED}No hints remaining!{C.RESET}")
                time.sleep(1)
                continue
            revealed = use_hint(word, guessed_correct)
            if revealed:
                guessed_correct.add(revealed)
                hints_left -= 1
                hints_used += 1
                print(f"  {C.YELLOW}[HINT] Hint used! The letter "
                      f"'{C.BOLD}{revealed.upper()}{C.RESET}{C.YELLOW}' is in the word.{C.RESET}")
                time.sleep(1.2)
            else:
                print(f"  {C.DIM}All letters are already revealed!{C.RESET}")
                time.sleep(1)
            continue

        # ── Handle invalid input ─────────────────────────────
        if error:
            print(f"  {C.RED}⚠ {error}{C.RESET}")
            time.sleep(1.2)
            continue

        # ── Process valid letter guess ───────────────────────
        if guess in word:
            guessed_correct.add(guess)
            print(f"  {C.GREEN}[OK] Great! '{guess.upper()}' is in the word!{C.RESET}")
        else:
            guessed_wrong.add(guess)
            remaining = lives_left - 1
            print(f"  {C.RED}[X] '{guess.upper()}' is not in the word. "
                  f"{remaining} {'life' if remaining == 1 else 'lives'} left.{C.RESET}")
        time.sleep(0.8)

    # ── End-of-game screen ───────────────────────────────────
    elapsed = time.time() - start_time
    clear_screen()
    print_banner()

    if won:
        score = calculate_score(
            remaining_lives = max_lives - len(guessed_wrong),
            difficulty      = difficulty,
            hints_used      = hints_used,
            elapsed         = elapsed,
        )
        rank = save_to_leaderboard(player_name, score, difficulty, word, elapsed)

        print(f"\n  {C.GREEN}{C.BOLD}*** YOU WON! ***{C.RESET}\n")
        print(f"  The word was: {C.BOLD}{C.GREEN}{word.upper()}{C.RESET}")
        print(f"  Time taken  : {C.CYAN}{format_time(elapsed)}{C.RESET}")
        print(f"  Hints used  : {hints_used}")
        print(f"  Your score  : {C.YELLOW}{C.BOLD}{score}{C.RESET}")
        if rank:
            print(f"  Leaderboard rank: {C.YELLOW}{C.BOLD}#{rank}{C.RESET}")
    else:
        # Show the final (dead) hangman
        display_hangman(6)
        print(f"\n  {C.RED}{C.BOLD}*** GAME OVER ***{C.RESET}\n")
        print(f"  The word was: {C.BOLD}{C.RED}{word.upper()}{C.RESET}")
        print(f"  Time taken  : {C.CYAN}{format_time(elapsed)}{C.RESET}")
        print(f"  Hints used  : {hints_used}")

    # ── Update lifetime stats ────────────────────────────────
    update_stats(difficulty, won, elapsed)
    print_separator()

    # ── Replay prompt ────────────────────────────────────────
    while True:
        again = input(f"\n  {C.CYAN}Play again? (y/n):{C.RESET} ").strip().lower()
        if again in ("y", "yes"):
            play_game(player_name, api_words)
            return
        if again in ("n", "no"):
            return
        print(f"  {C.RED}Please enter 'y' or 'n'.{C.RESET}")


# ══════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════

def main() -> None:
    """Application entry point — initialise and run the game."""
    clear_screen()
    print_banner()

    # ── Get player name ──────────────────────────────────────
    player_name = get_player_name()

    # ── Attempt to fetch word list from API ──────────────────
    print(f"\n  {C.DIM}Fetching word list from API…{C.RESET}", end="", flush=True)
    api_words = fetch_words_from_api()
    if api_words:
        print(f"\r  {C.GREEN}✔ Loaded {len(api_words):,} words from the API.{C.RESET}        ")
    else:
        print(f"\r  {C.YELLOW}⚠ API unavailable – using built-in word list.{C.RESET}  ")
    time.sleep(1)

    # ── Main application loop ────────────────────────────────
    while True:
        action = main_menu(player_name)

        if action == "play":
            play_game(player_name, api_words)

        elif action == "leaderboard":
            clear_screen()
            print_banner()
            display_leaderboard()
            input(f"\n  {C.DIM}Press Enter to return to menu…{C.RESET}")

        elif action == "stats":
            clear_screen()
            print_banner()
            display_stats()
            input(f"\n  {C.DIM}Press Enter to return to menu…{C.RESET}")

        elif action == "quit":
            clear_screen()
            print_banner()
            print(f"\n  {C.CYAN}Thanks for playing, {C.BOLD}{player_name}{C.RESET}"
                  f"{C.CYAN}! See you next time.{C.RESET}\n")
            print_separator()
            sys.exit(0)


if __name__ == "__main__":
    main()
