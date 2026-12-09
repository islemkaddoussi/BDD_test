"""Module de découverte : ouvre une application web avec Playwright et relève
les éléments interactifs de chaque page (inventaire JSON).

Usage :
    python -m src.discover --config config/saucedemo.yaml
"""
import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import yaml
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
AD_URL = re.compile(r"(googlesyndication|doubleclick|googleadservices|adservice\.google|googletagmanager|google-analytics)\.")

# Script exécuté dans la page : liste les éléments interactifs et visibles.
JS_COLLECT = """
() => {
  const sel = 'a[href], button, input, select, textarea, [role="button"], [role="link"], [role="checkbox"], [role="tab"]';
  const visible = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const labelOf = el => {
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) return l.innerText.trim();
    }
    const wrap = el.closest('label');
    if (wrap) return wrap.innerText.trim();
    if (el.placeholder) return el.placeholder.trim();
    if (el.value && ['submit', 'button'].includes(el.type)) return el.value.trim();
    if (el.tagName.toLowerCase() === 'select') {
      return (el.getAttribute('title') || el.getAttribute('data-test') || el.getAttribute('name') || el.id || '').replace(/[-_]+/g, ' ').trim();
    }
    return (el.innerText || el.getAttribute('title') || (el.getAttribute('data-test') || '').replace(/[-_]+/g, ' ')).trim().replace(/\\s+/g, ' ').slice(0, 80);
  };
  const roleOf = el => {
    const explicit = el.getAttribute('role');
    if (explicit) return explicit;
    const t = el.tagName.toLowerCase();
    if (t === 'a') return 'link';
    if (t === 'button') return 'button';
    if (t === 'select') return 'combobox';
    if (t === 'textarea') return 'textbox';
    if (t === 'input') {
      const type = (el.type || 'text').toLowerCase();
      if (['submit', 'button', 'reset'].includes(type)) return 'button';
      if (type === 'checkbox') return 'checkbox';
      if (type === 'radio') return 'radio';
      return 'textbox';
    }
    return t;
  };
  return Array.from(document.querySelectorAll(sel)).filter(visible).map(el => ({
    tag: el.tagName.toLowerCase(),
    role: roleOf(el),
    label: labelOf(el),
    type: el.type || null,
    name: el.getAttribute('name'),
    id: el.id || null,
    placeholder: el.getAttribute('placeholder'),
    test_id: el.getAttribute('data-test') || el.getAttribute('data-testid'),
    href: el.getAttribute('href'),
    options: el.tagName.toLowerCase() === 'select' ? Array.from(el.options).map(o => o.text.trim()) : null,
    context: (() => {
      const box = el.closest('li, tr, article, [class*="item"], [class*="card"], [class*="product"]');
      if (!box || box === el) return null;
      const first = (box.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean)[0];
      return first && first !== labelOf(el) ? first.slice(0, 80) : null;
    })(),
  }));
}
"""


# Messages d'erreur visibles. Certains éléments (icônes SVG de classe « error_icon ») n'ont pas d'innerText :
# on retombe sur textContent, et on ignore les textes vides ou en double.
JS_MESSAGES = """() => {
  const out = [];
  const sel = '[role="alert"], .error, [class*="error"], [data-test*="error"], [class*="alert"], [class*="invalid"], '
            + '[class*="danger"], [class*="success"], [class*="help-block"], [style*="color: red"], [style*="color:red"]';
  const shown = e => {          // seuls les messages réellement visibles (pas ceux masqués, comme un message de succès futur)
    const r = e.getBoundingClientRect(), st = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };
  document.querySelectorAll(sel).forEach(e => {
    if (!shown(e)) return;
    const text = ((e.innerText !== undefined ? e.innerText : e.textContent) || '').trim();
    if (text && !out.includes(text)) out.push(text);
  });
  return out;
}"""


def build_locator(el: dict) -> str:
    """Construit un sélecteur Playwright robuste, par ordre de préférence."""
    if el.get("test_id"):
        return f'[data-test="{el["test_id"]}"]'
    if el.get("id"):
        return f'#{el["id"]}'
    if el.get("label") and el["role"] in ("button", "link", "checkbox", "radio", "tab"):
        return f'get_by_role("{el["role"]}", name="{el["label"]}")'
    if el.get("placeholder"):
        return f'get_by_placeholder("{el["placeholder"]}")'
    if el.get("name"):
        return f'[name="{el["name"]}"]'
    if el.get("label"):
        return f'get_by_label("{el["label"]}")'
    return el["tag"]


def element_key(el: dict) -> tuple:
    return (el["role"], el["label"], el.get("test_id"), el.get("id"))


def reveal_hidden(page: Page, elements: list[dict]) -> list[dict]:
    """Ouvre les menus (boutons dont le libellé contient « menu ») et relève les éléments
    qui n'apparaissent qu'après ce clic. Chacun est marqué avec `revealed_by`.
    La page est rechargée ensuite pour revenir à son état initial."""
    known = {element_key(e) for e in elements}
    revealed = []
    for el in elements:
        if el["role"] != "button" or not re.search(r"\bmenu\b", el["label"] or "", re.I):
            continue
        try:
            if el.get("test_id"):
                button = page.locator(f'[data-test="{el["test_id"]}"]')
            elif el.get("id"):
                button = page.locator(f'[id="{el["id"]}"]')
            else:
                button = page.get_by_role("button", name=el["label"])
            button.first.click(timeout=3000)
            page.wait_for_timeout(500)
            for new in page.evaluate(JS_COLLECT):
                if element_key(new) not in known:
                    known.add(element_key(new))
                    new["locator"] = build_locator(new)
                    new["revealed_by"] = el["label"]
                    revealed.append(new)
            page.reload()
            page.wait_for_load_state("domcontentloaded")
        except Exception:      # un menu qui ne s'ouvre pas ne doit pas bloquer la découverte
            continue
    return revealed


def collect_page(page: Page) -> dict:
    """Relève l'inventaire de la page courante (y compris les éléments cachés derrière un menu)."""
    page.wait_for_load_state("domcontentloaded")
    elements = page.evaluate(JS_COLLECT)
    for el in elements:
        el["locator"] = build_locator(el)
    messages = page.evaluate(JS_MESSAGES)
    elements += reveal_hidden(page, elements)
    return {
        "url": page.url,
        "title": page.title(),
        "elements": elements,
        "messages": messages,
    }


def diagnostic(page: Page, what: str) -> str:
    """Message d'erreur qui décrit la page (adresse, titre, texte) et enregistre une capture d'écran."""
    shot = ROOT / "results" / "discover_erreur.png"
    try:
        shot.parent.mkdir(exist_ok=True)
        page.screenshot(path=str(shot))
        body = " ".join(page.locator("body").inner_text(timeout=2000).split())[:300]
    except Exception:
        body = "(page illisible)"
    return (f"{what} introuvable. Page : {page.url} | titre : « {page.title()} » | texte : {body} | "
            f"capture : {shot}")


def find_field(scope, label: str, wait_ms: int = 8000):
    """Trouve un champ par libellé, placeholder, rôle, name, id ou data-qa. Attend jusqu'à wait_ms qu'il apparaisse
    (page lente), puis retourne un locator de repli (qui n'existera pas : à tester avec count())."""
    label = label.strip()
    page = scope if hasattr(scope, "goto") else scope.page
    candidates = [scope.get_by_label(label, exact=False), scope.get_by_placeholder(label, exact=False),
                  scope.get_by_role("textbox", name=label),
                  scope.locator(f'[name="{label}"], [id="{label}"], [data-qa*="{label.lower().replace(" ", "-")}"]')]
    deadline = time.monotonic() + wait_ms / 1000
    while True:
        for loc in candidates:
            if loc.count():
                return loc.first
        if time.monotonic() >= deadline:
            return candidates[-1].first
        page.wait_for_timeout(300)


def click_submit(scope, label: str) -> None:
    """Clique sur le bouton de validation : par rôle et libellé, sinon bouton de type submit, sinon texte.
    Si rien n'est trouvé, l'erreur décrit la page (adresse, titre, texte) et une capture est enregistrée."""
    candidates = [scope.get_by_role("button", name=label), scope.locator("button[type=submit], input[type=submit]"),
                  scope.get_by_text(label, exact=True)]
    for loc in candidates:
        if loc.count():
            loc.first.click()
            return
    page = scope if hasattr(scope, "goto") else scope.page
    raise RuntimeError(diagnostic(page, f"Bouton « {label} »"))


def fill_and_submit(page: Page, login: dict, username: str | None, password: str | None) -> None:
    """Remplit les champs fournis (None = laissé vide) puis clique sur le bouton de connexion."""
    # Si la page a plusieurs formulaires (connexion + inscription, avec des champs de même libellé),
    # on travaille dans celui qui contient le champ mot de passe.
    pw_field = find_field(page, login["password_field"])
    if not pw_field.count():
        raise RuntimeError(diagnostic(page, f"Champ « {login['password_field']} » (la page n'est pas celle de connexion ?)"))
    form = pw_field.locator("xpath=ancestor::form[1]")
    scope = form if form.count() else page
    if username:
        field = find_field(scope, login["username_field"])
        if not field.count():
            raise RuntimeError(diagnostic(page, f"Champ « {login['username_field']} »"))
        field.fill(username)
    if password:
        pw_field.fill(password)
    click_submit(scope, login["submit_button"].strip())


def do_login(page: Page, base_url: str, login: dict) -> None:
    """Connexion générique avec le compte valide de la configuration."""
    page.goto(urljoin(base_url, login.get("url", "/")))
    fill_and_submit(page, login, login["username"], login["password"])
    page.wait_for_load_state("networkidle")


def probe_login_errors(page: Page, base_url: str, login: dict, test_data: dict) -> list[dict]:
    """Sonde les erreurs de connexion : soumet le formulaire dans plusieurs cas invalides
    et note les messages affichés, pour que les scénarios utilisent les vrais messages."""
    login_url = urljoin(base_url, login.get("url", "/"))
    wrong = test_data.get("wrong_password", "wrong_password_123")
    cases = [
        ("Les deux champs vides", None, None),
        ("Identifiant renseigné, mot de passe vide", login["username"], None),
        ("Identifiant vide, mot de passe renseigné", None, login["password"]),
        ("Identifiant valide, mot de passe incorrect", login["username"], wrong),
    ]
    locked = test_data.get("locked_user")
    if locked:
        cases.append(("Compte bloqué", locked["username"], locked["password"]))
    unknown = test_data.get("unknown_user")
    if unknown:
        cases.append(("Compte inexistant", unknown["username"], unknown["password"]))

    results = []
    for label, user, pwd in cases:
        page.goto(login_url)
        start_url = page.url
        fill_and_submit(page, login, user, pwd)
        page.wait_for_timeout(500)
        results.append({
            "case": label,
            "username": user,
            "messages": page.evaluate(JS_MESSAGES),
            "stayed_on_login_page": page.url == start_url,
            "url_after": page.url,
        })
    return results


def slug(path: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", path).strip("_")
    return s or "home"


def discover(config_path: Path, headless: bool = True) -> Path:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    base_url = cfg["base_url"]
    out_dir = ROOT / "inventory" / cfg["name"]
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context()
        context.route(AD_URL, lambda route: route.abort())      # publicités : elles recouvrent la page et faussent les clics
        page = context.new_page()
        page.on("dialog", lambda d: d.accept())                  # boîtes de dialogue natives (confirm/alert)

        # 1. Page de connexion (avant authentification)
        login = cfg.get("login")
        login_url = urljoin(base_url, (login or {}).get("url", "/"))
        page.goto(login_url)
        data = collect_page(page)
        if login:
            data["probes"] = probe_login_errors(page, base_url, login, cfg.get("test_data") or {})
            for pr in data["probes"]:
                print(f"[sonde] {pr['case']} -> {pr['messages'] or 'aucun message'}")
        (out_dir / "login_page.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[ok] login_page : {len(data['elements'])} éléments")

        # 2. Connexion puis pages demandées
        if login:
            do_login(page, base_url, login)
            try:
                still_login_form = find_field(page, login["password_field"], wait_ms=0).is_visible()
            except Exception:
                still_login_form = False
            if still_login_form:
                print("[ATTENTION] la connexion semble avoir échoué : le champ mot de passe est toujours affiché. "
                      "Vérifiez l'identifiant et le mot de passe (sur certains sites l'identifiant est une adresse e-mail). "
                      "Les pages suivantes seront explorées sans être connecté.")
        for path in cfg.get("pages_to_discover", []):
            page.goto(urljoin(base_url, path))
            data = collect_page(page)
            name = slug(path) + ".json"
            (out_dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[ok] {path} : {len(data['elements'])} éléments -> {name}")

        browser.close()
    return out_dir


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Découverte des éléments d'une application web")
    ap.add_argument("--config", required=True, help="fichier YAML de l'application cible")
    ap.add_argument("--headed", action="store_true", help="afficher le navigateur")
    args = ap.parse_args()
    out = discover(Path(args.config), headless=not args.headed)
    print(f"Inventaire écrit dans {out}")