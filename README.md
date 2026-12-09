# story2bdd

Génération de scénarios BDD (Gherkin) à partir de user stories, et automatisation de leur exécution
sur une application web réelle (Sujet 8).

## Pipeline

1. `stories/*.md` : user story + critères d'acceptation
2. `src/discover.py` : découverte des éléments de l'application (Playwright) -> `inventory/*.json`
3. `src/generate.py` : scénarios Gherkin (LLM) -> `features/*.feature`
4. `src/build_steps.py` : step definitions (LLM) -> `steps/*.py`  *(à venir)*
5. `src/run.py` : exécution (pytest-bdd + Playwright)  *(à venir)*
6. `src/evaluate.py` : clarté, exécutabilité, couverture  *(à venir)*

L'application cible est un paramètre : un fichier par application dans `config/`.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## Étape actuelle : découverte

```bash
python -m src.discover --config config/saucedemo.yaml
```

Résultat : un fichier JSON par page dans `inventory/<application>/`, avec pour chaque élément
interactif son rôle, son libellé et un sélecteur Playwright.

La découverte **sonde aussi les erreurs de connexion** (champs vides, mauvais mot de passe, compte
bloqué) et note les vrais messages affichés. Ils sont transmis au LLM pour que les scénarios
n'inventent pas de texte. Les comptes de test se déclarent dans `test_data` du fichier de config,
et `language` indique la langue de l'interface de l'application (celle des libellés et des messages).

## Étape suivante : génération des scénarios (LLM)

Trois fournisseurs, interchangeables (fichier `.env`, copié depuis `.env.example`) :

| Fournisseur | Quand l'utiliser | Réglage |
|---|---|---|
| Groq (API) | PC peu puissant, rapide, offre gratuite (sous limites) | `GROQ_API_KEY=...` (clé sur console.groq.com) |
| Anthropic (API) | optionnel, nécessite `pip install anthropic` | `ANTHROPIC_API_KEY=...` |
| Ollama (local) | gratuit, hors ligne | `ollama pull llama3.1:8b` puis `ollama serve` |

`LLM_PROVIDER=auto` (défaut) choisit Groq si une clé existe, sinon Anthropic, sinon Ollama.
Les noms de modèles Groq changent avec le temps : vérifiez la liste sur console.groq.com/docs/models.

### Utiliser le PC puissant du collègue
Sur son PC : installer Ollama, télécharger un gros modèle (`ollama pull qwen2.5:32b`), puis lancer
avec `OLLAMA_HOST=0.0.0.0` (Windows : variable d'environnement, puis redémarrer Ollama).
Sur votre PC, dans `.env` : `LLM_PROVIDER=ollama`, `OLLAMA_HOST=http://IP_DU_COLLEGUE:11434`,
`OLLAMA_MODEL=qwen2.5:32b`. Les deux PC doivent être sur le même réseau, et le pare-feu doit autoriser le port 11434.

### Lancer
```bash
python -m src.generate --story stories/login.md                    # sans inventaire
python -m src.generate --story stories/login.md --app saucedemo    # avec l'inventaire découvert (recommandé)
```
Résultat : `features/login.feature` et `results/generation_login.json` (fournisseur utilisé, nombre d'essais).
Si le Gherkin est invalide, l'erreur du parseur est renvoyée au LLM (3 essais maximum).