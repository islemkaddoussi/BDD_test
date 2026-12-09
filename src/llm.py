"""Accès au LLM avec deux fournisseurs interchangeables : Anthropic (API) et Ollama (local).

Choix du fournisseur (variable LLM_PROVIDER dans .env) :
  - "groq"      : force Groq (API gratuite/rapide, nécessite GROQ_API_KEY)
  - "anthropic" : force l'API Anthropic (nécessite ANTHROPIC_API_KEY)
  - "ollama"    : force Ollama (local, ou sur le PC d'un collègue via OLLAMA_HOST)
  - "auto"      : (défaut) Groq si clé, sinon Anthropic si clé, sinon Ollama s'il répond
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()

DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MAX_ATTEMPTS = 4      # essais en cas de limite de requêtes (429)
GROQ_MAX_WAIT = 90         # au-delà (en secondes), on n'attend pas : on signale l'erreur
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
DEFAULT_OLLAMA_MODEL = "llama3.1:8b"   # modèle léger ; un PC puissant peut prendre qwen2.5:32b, etc.
DEFAULT_OLLAMA_HOST = "http://localhost:11434"


class LLMError(RuntimeError):
    pass


def _ollama_host() -> str:
    return os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST).rstrip("/")


def ollama_available() -> bool:
    try:
        with urllib.request.urlopen(_ollama_host() + "/api/tags", timeout=2):
            return True
    except Exception:
        return False


def resolve_provider() -> str:
    provider = os.getenv("LLM_PROVIDER", "auto").lower()
    if provider in ("groq", "anthropic", "ollama"):
        return provider
    if os.getenv("GROQ_API_KEY"):
        return "groq"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if ollama_available():
        return "ollama"
    raise LLMError(
        "Aucun LLM disponible : renseignez GROQ_API_KEY (ou ANTHROPIC_API_KEY) dans .env, "
        "ou lancez Ollama (ollama serve) / indiquez OLLAMA_HOST."
    )


def _call_groq(system: str, user: str, max_tokens: int) -> str:
    """Groq expose une API compatible OpenAI : aucun package supplémentaire nécessaire."""
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise LLMError("GROQ_API_KEY absente de l'environnement (.env).")
    payload = {
        "model": os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        GROQ_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            # Sans User-Agent explicite, le pare-feu de Groq peut refuser la requête (403).
            "User-Agent": "story2bdd/0.1",
        },
    )
    for attempt in range(1, GROQ_MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:400]
            if e.code == 429:
                wait = _retry_wait(e, detail)
                if wait > GROQ_MAX_WAIT or attempt == GROQ_MAX_ATTEMPTS:
                    per_day = " (limite JOURNALIÈRE : changez de modèle ou de fournisseur)" if "per day" in detail else ""
                    raise LLMError(
                        f"Groq : limite de requêtes atteinte (429), attente demandée ~{int(wait)} s{per_day}. {detail}"
                    ) from e
                print(f"[groq] limite atteinte, attente de {int(wait) + 1} s (essai {attempt}/{GROQ_MAX_ATTEMPTS})...")
                time.sleep(wait + 1)
                continue
            if e.code in (401, 403):
                raise LLMError(f"Groq : clé refusée ou accès bloqué ({e.code}). {detail}") from e
            raise LLMError(f"Groq : erreur HTTP {e.code}. {detail}") from e
        except urllib.error.URLError as e:
            raise LLMError(f"Groq injoignable ({e}). Vérifiez votre connexion internet.") from e
    raise LLMError("Groq : échec après plusieurs essais.")


def _parse_duration(token: str) -> float:
    """'7m12.5s' -> 432.5 ; '850ms' -> 0.85"""
    factor = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(v) * factor[u] for v, u in re.findall(r"([\d.]+)(ms|h|m|s)", token))


def _retry_wait(e: urllib.error.HTTPError, detail: str) -> float:
    """Durée d'attente demandée par Groq (en-tête Retry-After, sinon message), 10 s par défaut."""
    header = e.headers.get("retry-after") if e.headers else None
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    m = re.search(r"try again in ([\w.]+)", detail)
    if m:
        wait = _parse_duration(m.group(1))
        if wait > 0:
            return wait
    return 10.0


def _call_anthropic(system: str, user: str, max_tokens: int) -> str:
    try:
        import anthropic
    except ImportError as e:
        raise LLMError("Package 'anthropic' manquant : pip install anthropic") from e
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise LLMError("ANTHROPIC_API_KEY absente de l'environnement (.env).")
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL),
        max_tokens=max_tokens,
        temperature=0.2,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if b.type == "text")


def _call_ollama(system: str, user: str, max_tokens: int) -> str:
    payload = {
        "model": os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": max_tokens},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        _ollama_host() + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        # Un petit PC peut être lent : délai généreux.
        with urllib.request.urlopen(req, timeout=int(os.getenv("OLLAMA_TIMEOUT", "600"))) as r:
            return json.load(r)["message"]["content"]
    except urllib.error.URLError as e:
        raise LLMError(
            f"Ollama injoignable sur {_ollama_host()} ({e}). "
            "Vérifiez 'ollama serve' et que le modèle est téléchargé (ollama pull <modèle>)."
        ) from e


def complete(system: str, user: str, max_tokens: int = 2000) -> tuple[str, str]:
    """Retourne (texte, fournisseur_utilisé)."""
    provider = resolve_provider()
    fn = {"groq": _call_groq, "anthropic": _call_anthropic, "ollama": _call_ollama}[provider]
    return fn(system, user, max_tokens), provider