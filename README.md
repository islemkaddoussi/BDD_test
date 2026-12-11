# Story2BDD

Génération de scénarios BDD (Gherkin) à partir de user stories, génération des step definitions, exécution sur
une application web réelle et évaluation de la qualité (Sujet 8).

L'outil est **générique** : l'application testée est un paramètre (`config/<application>.yaml`, ou le formulaire de
l'interface). Seuls les fichiers de configuration et les stories changent d'une application à l'autre.

## Principe

```
user story (.md)  ──►  découverte de l'application (Playwright)  ──►  inventaire (JSON)
        │                                                                   │
        └──────────────► LLM : scénarios Gherkin (.feature) ◄───────────────┤
                                  │                                         │
                                  └────► LLM : step definitions (Python) ◄──┘
                                                   │
                         pytest-bdd + Playwright : exécution sur l'application
                                                   │
                       réparation (LLM) ──► évaluation ──► contrôle négatif
```

| Étape | Module | Résultat |
|---|---|---|
| Découverte (éléments, messages, essais de connexion invalides) | `src/discover.py` (Playwright) | `inventory/<app>/*.json` |
| Scénarios Gherkin, validés par le parseur officiel, tagués `@AC<n>` | `src/generate.py` (LLM) | `features/<story>.feature` |
| Step definitions (pytest-bdd + Playwright) avec contrôles automatiques | `src/build_steps.py` (LLM) | `steps/test_<story>.py` |
| Exécution (pytest-bdd relie scénarios et fonctions, Playwright agit) | `src/run.py` | `results/run_<story>.json`, rapport JUnit, `reports/<story>.html` |
| Réparation des scénarios en échec (garde la meilleure version) | `src/repair.py` (LLM) | `results/repair_<story>.json` |
| Évaluation : clarté, exécutabilité, couverture | `src/evaluate.py` | `results/eval_<story>.json` |
| Contrôle négatif : une vérification falsifiée est-elle détectée ? | `src/negative_control.py` | `results/negctl_<story>.json` |
| Enchaînement complet sur plusieurs stories | `src/pipeline.py` | `results/summary.csv` / `.md` |
| Interface web et démos rejouables | `app.py`, `src/ui_data.py` | `demos/<nom>/` |

Qui fait quoi : **le LLM écrit** les scénarios et le code des steps ; **le code du projet vérifie** (syntaxe, steps tous
définis, sélecteurs présents dans l'inventaire, imports autorisés) et **mesure** ; **pytest-bdd** crée un test par
scénario et le relie aux fonctions ; **Playwright** pilote le navigateur ; **pytest** donne le verdict.

## Installation

Python 3.11 ou plus récent.

```powershell
python -m venv .venv
.venv\Scripts\activate            # Linux / macOS : source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Pour reproduire exactement un environnement testé : `pip freeze > requirements-lock.txt`, puis
`pip install -r requirements-lock.txt`.

## Configuration du LLM (`.env`)

Copier `.env.example` en `.env` et choisir un fournisseur. Les trois sont interchangeables :

- **Groq** (par défaut) : gratuit avec limites quotidiennes ; modèle conseillé `openai/gpt-oss-120b`.
- **Ollama** : modèle local, sans quota (`ollama pull <modèle>`).
- **Anthropic** : optionnel (`pip install anthropic`).

Variables utiles : `GROQ_MODEL`, `OLLAMA_MODEL`, `ANTHROPIC_MODEL`, `JUDGE_MODEL` (modèle **différent** pour le juge,
pour éviter qu'un modèle note son propre travail), `STEPS_MAX_TOKENS` (à réduire, par exemple 3000, si Groq répond
« 413 »). Le fichier `.env` contient des secrets : il ne doit jamais être publié.

## Utilisation avec l'interface

```powershell
streamlit run app.py
```

1. Saisir l'URL de l'application, les identifiants de test et les user stories (séparées par `---`).
2. Lancer l'analyse : découverte, génération, exécution, réparation, évaluation (et contrôle négatif en option).
3. Enregistrer l'exécution comme **démo** : l'onglet « Rejouer une démo » affiche les résultats sans réseau, sans LLM
   et sans navigateur. Les identifiants de connexion sont masqués dans les démos.

## Utilisation en ligne de commande

```powershell
python -m src.discover --config config/saucedemo.yaml
python -m src.pipeline --app saucedemo --only login,cart --repair 2 --judge
python -m src.negative_control --app saucedemo --only login,cart
python -m src.summarize
```

Chaque étape existe aussi seule : `python -m src.generate`, `src.build_steps`, `src.run`, `src.repair`,
`src.evaluate` (voir l'en-tête de chaque fichier).

### Format d'une user story (`stories/<nom>.md`)

```markdown
# Panier

En tant que client, je veux ajouter des produits au panier.

## Critères d'acceptation
1. Je peux ajouter un produit au panier.
2. Le panier affiche les produits ajoutés.
```

Les critères doivent être **numérotés** : ils deviennent les tags `@AC1`, `@AC2`… et servent à mesurer la couverture.

### Configuration d'une application (`config/<app>.yaml`)

Voir `config/automationexercise.example.yaml` : URL de base, langue, page et champs de connexion, données de test
(compte valide, compte bloqué, mauvais mot de passe), pages à explorer. Les vrais identifiants vont dans un fichier
ignoré par git, jamais dans un exemple.

## Mesures

- **Clarté** : 10 règles automatiques (ordre Given/When/Then, longueur, absence de détail technique, tag de critère…),
  plus une note facultative d'un juge LLM qui reçoit la story et ses critères.
- **Exécutabilité** : steps définis, taux de réussite des scénarios avant et après réparation, causes d'échec classées.
- **Couverture** : *couverte* (un scénario porte le tag du critère), *vérifiée* (tous les scénarios du critère
  réussissent, choix volontairement strict), *partielle* (au moins un réussit).
- **Contrôle négatif** : une valeur attendue est falsifiée ; si le test échoue, la vérification est bien réelle.

## Limites connues

- Les résultats ont été obtenus sur **deux sites publics de démonstration** (saucedemo.com, automationexercise.com),
  qui peuvent changer ou être indisponibles. Un résultat est daté et lié à un site à un instant donné.
- Un LLM n'est pas déterministe : deux exécutions identiques peuvent donner des résultats différents. La variance
  n'a pas été mesurée (coût en appels LLM).
- La clarté par règles ne remplace pas une lecture humaine ; la couverture dépend des tags `@AC<n>` posés par le LLM
  (les incohérences probables sont signalées dans `tags_suspects`) ; le juge LLM reste un indicateur, pas une vérité.
- Un critère absent de la story n'est jamais testé : l'outil ne teste pas « toutes les possibilités ».
- La découverte explore les pages configurées, pas tout le site.

## Tests du projet

```powershell
python -m pytest
```

Les tests unitaires (`tests/`) n'utilisent ni réseau, ni LLM, ni navigateur : ils vérifient les analyseurs, les règles
d'évaluation, la réparation, le contrôle négatif et la préparation des données de l'interface.

## Sécurité

- Ne jamais publier `.env`, `config/<app>.yaml` contenant de vrais comptes, ni `results/`, `demos/` non vérifiés
  (`.gitignore` les exclut).
- Le code généré par le LLM est exécuté : il est limité à une liste blanche d'imports et sans `eval`/`exec`/`open`.
  Utilisez uniquement des comptes de test.