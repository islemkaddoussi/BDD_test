"""Génération des step definitions (pytest-bdd + Playwright) à partir d'un .feature et de l'inventaire.

Usage :
    python -m src.build_steps --feature features/login.feature --app saucedemo
Résultat : steps/test_<nom>.py (+ results/steps_<nom>.json)
"""
import argparse
import ast
import json
import os
import re
from pathlib import Path

from src.generate import compress_lines, format_test_data, load_config
from src.llm import LLMError, complete

ROOT = Path(__file__).resolve().parent.parent
MAX_ATTEMPTS = 3


def steps_max_tokens() -> int:
    """Budget de réponse pour les steps (STEPS_MAX_TOKENS). Réduire (ex. 3000) si Groq répond 413 (requête trop grosse)."""
    return int(os.getenv("STEPS_MAX_TOKENS", "5000"))


SYSTEM = "Tu écris uniquement du code Python (pytest-bdd + Playwright) valide, sans commentaire autour."

STEP_RE = re.compile(r"^\s*(Given|When|Then|And|But)\s+(.+?)\s*$")
HEADER = (
    '"""Step definitions générées par src/build_steps.py (régénérer plutôt qu\'éditer à la main)."""\n'
    "from pytest_bdd import scenarios\n\n"
)


def feature_steps(text: str) -> list[tuple[str, str]]:
    """Liste (type, texte) des steps du .feature ; And/But héritent du type précédent."""
    steps, current = [], "given"
    for line in text.splitlines():
        m = STEP_RE.match(line)
        if m:
            kw, body = m.groups()
            if kw in ("Given", "When", "Then"):
                current = kw.lower()
            steps.append((current, body))
    return steps


def inventory_with_locators(app: str) -> str:
    folder = ROOT / "inventory" / app
    if not folder.exists():
        raise SystemExit(f"Inventaire introuvable : {folder}. Lancez d'abord src.discover.")
    lines = []
    for f in sorted(folder.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        lines.append(f"Page « {data['title']} » ({data['url']}) :")
        entries = []
        for el in data["elements"]:
            extra = ""
            if el.get("context"):
                extra += f" (dans « {el['context']} »)"
            if el.get("options"):
                extra += " options : " + " | ".join(f"« {o} »" for o in el["options"])
            if el.get("revealed_by"):
                extra += f" (visible seulement après un clic sur « {el['revealed_by']} »)"
            entries.append((el["role"], el["label"], f"  - {el['role']} « {el['label']} »{extra} -> {el['locator']}"))
        lines += compress_lines(entries)
        for pr in data.get("probes", []):
            msgs = " | ".join(pr["messages"]) if pr["messages"] else "aucun message"
            stay = "reste sur la page de connexion" if pr["stayed_on_login_page"] else f"va sur {pr['url_after']}"
            lines.append(f"  - essai réel « {pr['case']} » -> message : « {msgs} » ; {stay}")
    return "\n".join(lines)


def extract_python(text: str) -> str:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


def step_patterns(code: str) -> list[tuple[str, str, str]]:
    """Extrait (type, genre, motif) des décorateurs @given/@when/@then du code."""
    out = []
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                    and dec.func.id in ("given", "when", "then") and dec.args):
                continue
            arg = dec.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                out.append((dec.func.id, "str", arg.value))
            elif (isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute)
                  and arg.func.attr in ("parse", "cfparse", "re")
                  and arg.args and isinstance(arg.args[0], ast.Constant)):
                out.append((dec.func.id, arg.func.attr, arg.args[0].value))
    return out


def _matches(kind: str, pattern: str, text: str) -> bool:
    try:
        if kind == "str":
            return pattern == text
        if kind == "re":
            return re.fullmatch(pattern, text) is not None
        parts = re.split(r"\{[^}]*\}", pattern)          # parse / cfparse : {nom} ou {nom:type}
        return re.fullmatch(".+?".join(re.escape(p) for p in parts), text) is not None
    except re.error:
        return False


def undefined_steps(steps: list[tuple[str, str]], patterns: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    missing = []
    for stype, text in dict.fromkeys(steps):               # sans doublons, ordre conservé
        if not any(t == stype and _matches(k, p, text) for t, k, p in patterns):
            missing.append((stype, text))
    return missing


FIXTURES = {"locate", "page", "base_url", "app_config"}


def undeclared_fixtures(code: str) -> list[tuple[str, list[str]]]:
    """Fonctions de steps qui utilisent une fixture (locate, page...) absente de leurs paramètres."""
    out = []
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, ast.FunctionDef):
            continue
        a = node.args
        params = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
        used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        assigned = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        bad = sorted((used & FIXTURES) - params - assigned)
        if bad:
            out.append((node.name, bad))
    return out


ALLOWED_IMPORTS = {"re", "time", "json", "math", "datetime", "random", "string", "typing", "collections",
                   "pytest", "pytest_bdd", "playwright"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open"}


def unsafe_code(code: str) -> list[str]:
    """Le code vient d'un LLM et sera exécuté : on refuse tout import hors liste blanche (os, subprocess, requests...)
    et les appels eval/exec/open. Retourne la liste des problèmes (vide si le code est acceptable)."""
    problems = []
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""] if node.level == 0 else ["."]
        else:
            mods = []
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS):
                problems.append(f"appel interdit : {node.func.id}()")
        for m in mods:
            if m.split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"import interdit : {m or 'relatif'}")
    return list(dict.fromkeys(problems))


def check_code(code: str, steps: list[tuple[str, str]]) -> str | None:
    """None si le code est valide et couvre tous les steps, sinon description du problème."""
    try:
        patterns = step_patterns(code)
    except SyntaxError as e:
        return f"Erreur de syntaxe Python : {e}"
    unsafe = unsafe_code(code)
    if unsafe:
        return ("Le code contient des éléments non autorisés (seuls re, time, json, math, datetime, random, string, "
                "typing, collections, pytest, pytest_bdd et playwright sont permis) :\n" + "\n".join(f"- {u}" for u in unsafe))
    missing = undefined_steps(steps, patterns)
    if missing:
        listing = "\n".join(f'- @{t}  "{s}"' for t, s in missing)
        return "Ces steps du .feature n'ont aucun step definition correspondant :\n" + listing
    undeclared = undeclared_fixtures(code)
    if undeclared:
        return ("Ces fonctions utilisent une fixture sans la déclarer en paramètre (NameError à l'exécution) :\n"
                + "\n".join(f"- {fn}() utilise {', '.join(names)}" for fn, names in undeclared))
    if re.search(r"expect\(.*\)\.first\.", code):
        return "`expect(x).first` n'existe pas : écris `expect(x.first).to_be_visible()` (le .first va dans expect)."
    if re.search(r"to_have_url\(\s*re\.compile\(\s*r?[\"']\^/", code):
        return ("L'URL de la page est absolue (https://hote/chemin) : une regex ancrée par `^/` ne correspond jamais. "
                "Utilise par exemple `re.compile(r\"/inventory\\.html$\")` (sans `^`).")
    return None


def _arg_pattern(arg) -> tuple[str | None, str | None]:
    """(genre, motif) du premier argument d'un décorateur de step, ou (None, None)."""
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return "str", arg.value
    if (isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute) and arg.func.attr in ("parse", "cfparse", "re")
            and arg.args and isinstance(arg.args[0], ast.Constant) and isinstance(arg.args[0].value, str)):
        return arg.func.attr, arg.args[0].value
    return None, None


def add_missing_step_types(code: str, steps: list[tuple[str, str]]) -> tuple[str, int]:
    """Corrige le cas où un step est défini avec le mauvais mot-clé (@when au lieu de @given, par exemple,
    parce que And/But héritent du mot-clé précédent) : ajoute le décorateur du bon type à la même fonction.
    Retourne (code corrigé, nombre de décorateurs ajoutés)."""
    missing = undefined_steps(steps, step_patterns(code))
    if not missing:
        return code, 0
    tree = ast.parse(code)
    inserts: dict[tuple[int, str], str] = {}
    for stype, text in missing:
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                        and dec.func.id in ("given", "when", "then") and dec.args):
                    continue
                kind, pattern = _arg_pattern(dec.args[0])
                if kind and _matches(kind, pattern, text):
                    segment = ast.get_source_segment(code, dec) or ""
                    inserts[(dec.lineno, stype)] = " " * max(dec.col_offset - 1, 0) + "@" + segment.replace(dec.func.id, stype, 1)
                    break
    lines = code.splitlines()
    for (lineno, _), new_line in sorted(inserts.items(), reverse=True):
        lines.insert(lineno - 1, new_line)
    return "\n".join(lines), len(inserts)


def allowed_selectors(app: str) -> set[str]:
    """Sélecteurs CSS présents dans l'inventaire (sous leurs formes d'écriture courantes)."""
    allowed = {"body", "html"}
    for f in (ROOT / "inventory" / app).glob("*.json"):
        for el in json.loads(f.read_text(encoding="utf-8")).get("elements", []):
            loc = el.get("locator", "")
            if loc and not loc.startswith("get_by_"):
                allowed.add(loc)
            for attr, value in (("data-test", el.get("test_id")), ("id", el.get("id")), ("name", el.get("name"))):
                if value:
                    allowed.update({f'[{attr}="{value}"]', f"[{attr}='{value}']"})
            if el.get("id"):
                allowed.add(f'#{el["id"]}')
    return allowed


def unknown_selectors(code: str, allowed: set[str]) -> list[str]:
    """Chaînes passées à page.locator(...) qui ne figurent pas dans l'inventaire (sélecteurs probablement inventés)."""
    found = []
    for node in ast.walk(ast.parse(code)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "locator"
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            sel = node.args[0].value
            if sel not in allowed and sel not in found:
                found.append(sel)
    return found


def build_prompt(feature_text: str, app: str) -> str:
    return (
        (ROOT / "prompts" / "generate_steps.md").read_text(encoding="utf-8")
        .replace("<<FEATURE>>", feature_text)
        .replace("<<TEST_DATA>>", format_test_data(load_config(app)))
        .replace("<<INVENTORY>>", inventory_with_locators(app))
    )


def build_steps(feature_path: Path, app: str) -> tuple[str, dict]:
    feature_text = feature_path.read_text(encoding="utf-8")
    steps = feature_steps(feature_text)
    if not steps:
        raise SystemExit(f"Aucun step trouvé dans {feature_path}")

    prompt = build_prompt(feature_text, app)
    info = {"attempts": 0, "provider": None, "errors": [], "steps_total": len(set(steps))}
    allowed = allowed_selectors(app)
    user = prompt
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Marge large : un modèle « raisonneur » (gpt-oss) dépense une partie de ce budget à réfléchir.
        raw, provider = complete(SYSTEM, user, max_tokens=steps_max_tokens())
        info.update(attempts=attempt, provider=provider)
        code = re.sub(r"^\s*scenarios\(.*\)\s*$", "", extract_python(raw), flags=re.M).strip()
        try:
            code, info["decorateurs_corriges"] = add_missing_step_types(code, steps)
        except SyntaxError:
            pass                                   # code invalide : signalé par check_code ci-dessous
        error = check_code(code, steps)
        unknown: list[str] = []
        if error is None:
            unknown = unknown_selectors(code, allowed)
            if unknown and attempt < MAX_ATTEMPTS:      # au dernier essai, on garde le code et on note les sélecteurs
                error = (
                    "Ces sélecteurs CSS ne sont pas dans l'inventaire (ils sont probablement inventés) :\n"
                    + "\n".join(f"- {s}" for s in unknown)
                    + "\nUtilise uniquement les locators de l'inventaire ou locate(nom)."
                )
        if error is None:
            info["selecteurs_hors_inventaire"] = unknown
            final = HEADER + code + f'\n\n\nscenarios("../features/{feature_path.name}")\n'
            return final, info
        info["errors"].append(error)
        user = (
            prompt
            + "\n\nTa réponse précédente a un problème :\n" + error
            + "\n\nCode précédent :\n```python\n" + code + "\n```\n"
            + "Corrige-le et renvoie le fichier complet dans un seul bloc ```python."
        )
    # Garde la dernière réponse brute du LLM pour comprendre l'échec (réponse tronquée ? mauvais format ?).
    dump = ROOT / "results" / f"steps_{feature_path.stem}_derniere_reponse.txt"
    try:
        dump.parent.mkdir(exist_ok=True)
        dump.write_text(raw, encoding="utf-8")
    except OSError:
        pass
    raise LLMError(
        f"Steps toujours invalides après {MAX_ATTEMPTS} essais : {info['errors'][-1]} "
        f"[réponse brute : {dump.name}]"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=".feature + inventaire -> step definitions")
    ap.add_argument("--feature", required=True)
    ap.add_argument("--app", required=True, help="nom de l'application (config/<app>.yaml et inventory/<app>/)")
    args = ap.parse_args()

    feature = Path(args.feature)
    code, info = build_steps(feature, args.app)
    out = ROOT / "steps" / f"test_{feature.stem}.py"
    out.write_text(code, encoding="utf-8")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / f"steps_{feature.stem}.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[ok] {out} (fournisseur : {info['provider']}, essais : {info['attempts']})")


if __name__ == "__main__":
    main()