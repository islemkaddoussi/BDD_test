"""Interface Story2BDD.  Lancer :  streamlit run app.py

- « Rejouer une démo » : affiche une exécution déjà enregistrée (aucun LLM, aucun navigateur, aucun réseau).
- « Nouvelle analyse » : URL + user stories -> découverte, génération, exécution, réparation, évaluation.
"""
import pandas as pd
import streamlit as st
import yaml

from src import ui_data as ud

st.set_page_config(page_title="Story2BDD", layout="wide")


def fmt(x, suffix=" %"):
    return "n/a" if x is None else f"{x}{suffix}"


def render_results(rows: list[dict]) -> None:
    if not rows:
        st.info("Aucun résultat à afficher.")
        return
    s = ud.summarize(rows)
    st.subheader(f"Résultats : {s['stories']} stories, {s['scenarios']} scénarios")
    cols = st.columns(6 if s["negctl_pct"] is not None else 5)
    cols[0].metric("Réussite finale", fmt(s["reussite_finale"]))
    cols[1].metric("Avant réparation", fmt(s["reussite_avant"]))
    cols[2].metric("Couverture vérifiée", fmt(s["couverture_verifiee"]))
    cols[3].metric("Clarté (règles)", fmt(s["clarte_regles"]))
    cols[4].metric("Clarté (juge LLM)", fmt(s["clarte_juge"], "/5"))
    if s["negctl_pct"] is not None:
        cols[5].metric("Tests qui détectent une erreur", fmt(s["negctl_pct"]),
                       help="Contrôle négatif : on falsifie la valeur attendue d'un step « Then » ; un bon test doit alors échouer.")

    table = pd.DataFrame([{
        "Story": r["story"], "Scénarios": r["scenarios"], "Steps définis %": r["steps_definis"],
        "Réussite avant réparation %": r["reussite_avant"], "Réussite finale %": r["reussite_finale"],
        "Couverture vérifiée %": r["couverture_verifiee"], "Détecte une erreur %": r["negctl_pct"],
        "Clarté règles %": r["clarte_regles"],
        "Juge /5": r["clarte_juge"],
    } for r in rows])
    st.dataframe(table, hide_index=True, use_container_width=True)

    if any(r["tours_reparation"] for r in rows):
        st.caption("Effet de la réparation automatique (taux de scénarios réussis par story)")
        st.bar_chart(pd.DataFrame({"Avant réparation": [r["reussite_avant"] for r in rows],
                                   "Après réparation": [r["reussite_finale"] for r in rows]},
                                  index=[r["story"] for r in rows]))

    st.subheader("Détail par story")
    for r in rows:
        ok = r["reussite_finale"] == 100
        with st.expander(f"{'✅' if ok else '⚠️'} {r['story']} : {fmt(r['reussite_finale'])} de réussite, "
                         f"{r['scenarios']} scénarios"):
            tabs = st.tabs(["Scénarios générés", "Exécution", "Clarté", "Steps générés", "User story"])
            with tabs[0]:
                st.code(r["feature"] or "(fichier absent)", language="gherkin")
            with tabs[1]:
                ex = pd.DataFrame([{"Scénario": x["scenario"], "Statut": ("✅ " if x["status"] == "réussi" else "❌ ") + x["status"],
                                    "Cause": x["cause"]} for x in r["execution"]])
                st.dataframe(ex, hide_index=True, use_container_width=True)
                if r["reparation"]:
                    rep = r["reparation"]
                    st.write(f"Réparation automatique : {rep['avant_pct']} % → {rep['apres_pct']} % en {rep['tours']} tour(s).")
                neg = r["controle_negatif"]
                if neg and neg["scenarios"]:
                    st.write(f"Contrôle négatif : {neg['detectes']}/{neg['mutables']} scénarios détectent une valeur attendue "
                             f"falsifiée ; survivants (ne vérifient pas ce qu'ils annoncent) : {neg['survivants']} ; "
                             f"indéterminés : {neg['indetermines']}.")
                    st.dataframe(pd.DataFrame([{"Scénario": x["scenario"], "Step falsifié": x["step"], "Résultat": x["statut"]}
                                               for x in neg["scenarios"]]), hide_index=True, use_container_width=True)
                if r["causes"]:
                    st.write("Causes d'échec : " + "; ".join(f"{n} × {k}" for k, n in r["causes"].items()))
                if r["rapport_html"]:
                    st.download_button("Télécharger le rapport de tests (HTML)", r["rapport_html"].read_bytes(),
                                       file_name=r["rapport_html"].name, mime="text/html", key=f"rep_{r['story']}")
            with tabs[2]:
                st.write(f"Règles respectées (calcul déterministe, 10 règles) : {fmt(r['clarte_regles'])} ; "
                         f"juge LLM : {fmt(r['clarte_juge'], '/5')}")
                ji = r["juge_info"]
                if ji.get("modele") or ji.get("fournisseur"):
                    st.caption(f"Juge : {ji.get('fournisseur') or '?'} / {ji.get('modele') or '?'} — "
                               + ("modèle différent de celui qui génère les scénarios."
                                  if ji.get("modele_distinct_du_generateur") else
                                  "le même modèle que celui qui génère les scénarios (biais d'auto-évaluation possible)."))
                bad = [d for d in r["clarte_details"] if d["echecs"]]
                for d in bad:
                    st.write(f"- {d['scenario']} : {', '.join(d['echecs'])}")
                if not bad:
                    st.write("Toutes les règles sont respectées.")
                if r["juge_details"]:
                    st.dataframe(pd.DataFrame(r["juge_details"]), hide_index=True, use_container_width=True)
            with tabs[3]:
                st.code(r["steps_code"] or "(fichier absent)", language="python")
            with tabs[4]:
                st.markdown(r["story_md"] or "(fichier absent)")


def replay_page() -> None:
    snaps = ud.list_snapshots()
    if not snaps:
        st.info("Aucune démo enregistrée. Lancez une analyse puis enregistrez-la, ou utilisez "
                "`python -m src.ui_data snapshot ...` (voir le README).")
        return
    names = [s["name"] for s in snaps]
    chosen = st.selectbox("Démo enregistrée", names)
    meta, rows = ud.load_snapshot(chosen)
    st.caption(f"Application : {meta['app']} ({meta.get('url') or 'URL non renseignée'}) · "
               f"enregistrée le {meta['created']} · modèle : {meta.get('provider') or '?'} / {meta.get('model') or '?'}")
    if meta.get("note"):
        st.write(meta["note"])
    render_results(rows)


def analysis_page() -> None:
    st.write("Renseignez l'application et vos user stories : l'outil découvre le site, génère les scénarios Gherkin "
             "et les step definitions, exécute les tests, répare les échecs et évalue le résultat.")
    with st.form("analyse"):
        url = st.text_input("URL de l'application", "https://www.saucedemo.com")
        c1, c2 = st.columns(2)
        language = c1.selectbox("Langue de l'interface de l'application", ["anglais", "français"])
        pages = c2.text_area("Pages à explorer après connexion (une par ligne, chemin relatif)", "/inventory.html\n/cart.html")
        needs_login = st.checkbox("L'application demande une connexion", value=True)
        login_path = st.text_input("Chemin de la page de connexion (relatif à l'URL)", "/")
        l1, l2, l3 = st.columns(3)
        username_field = l1.text_input("Libellé du champ identifiant", "Username")
        password_field = l2.text_input("Libellé du champ mot de passe", "Password")
        submit_button = l3.text_input("Libellé du bouton de connexion", "Login")
        u1, u2, u3 = st.columns(3)
        username = u1.text_input("Identifiant de test valide", "standard_user")
        password = u2.text_input("Mot de passe de test valide", "secret_sauce", type="password")
        locked = u3.text_input("Compte bloqué (facultatif)", "locked_out_user")
        extra_text = st.text_area(
            "Données de test supplémentaires (facultatif, format YAML) : comptes inexistants, termes de recherche, "
            "données de formulaire... Ces valeurs sont transmises au LLM telles quelles.",
            "", height=120, placeholder="search_terms:\n  with_results: dress\ncontact_form:\n  name: Test User")
        stories_text = st.text_area("User stories (séparées par une ligne ---, critères d'acceptation numérotés)",
                                    ud.STORY_TEMPLATE, height=320)
        o1, o2 = st.columns(2)
        repair = o1.slider("Tours de réparation automatique", 0, 3, 2)
        judge = o2.checkbox("Noter la clarté avec un LLM juge (plus d'appels au LLM)", value=False)
        pause = st.slider("Pause entre deux stories (secondes) : évite les limites de requêtes du fournisseur LLM", 0, 60, 15)
        negctl = st.checkbox("Contrôle négatif : vérifier que les tests détectent vraiment une erreur "
                             "(ré-exécute les tests avec une valeur attendue falsifiée, sans appel au LLM)", value=True)
        go = st.form_submit_button("Lancer l'analyse", type="primary")

    if go:
        stories, warnings = ud.parse_stories(stories_text)
        if not url.strip() or not stories:
            st.error("Renseignez une URL et au moins une user story.")
            return
        for w in warnings:
            st.warning(w)
        try:
            extra = yaml.safe_load(extra_text) if extra_text.strip() else {}
            if not isinstance(extra, dict):
                raise ValueError("le contenu doit être une liste de clés : valeurs")
        except Exception as e:
            st.error(f"Données de test supplémentaires invalides : {e}")
            return
        login = {"url": login_path or "/", "username_field": username_field, "password_field": password_field,
                 "submit_button": submit_button, "username": username, "password": password} if needs_login else None
        cfg = ud.build_config(url, language, login, {"username": locked, "password": password} if locked else None,
                              None, pages.splitlines(), extra)
        ud.write_config(cfg)
        names = ud.write_stories(stories)
        app = cfg["name"]

        with st.status("Analyse en cours...", expanded=True) as status:
            log, lines = st.empty(), []

            def on_line(line: str) -> None:
                if not ud.is_noise(line):
                    lines.append(line)
                    log.code("\n".join(lines[-30:]))

            st.write("1. Découverte des éléments de l'application")
            if ud.run_command(ud.discover_cmd(app), on_line) != 0:
                status.update(label="La découverte a échoué (voir le journal)", state="error")
                return
            st.write("2. Génération, exécution, réparation et évaluation")
            rc = ud.run_command(ud.pipeline_cmd(app, names, repair, judge, pause), on_line)
            if negctl:
                st.write("3. Contrôle négatif")
                ud.run_command(ud.negctl_cmd(app, names), on_line)
            done = len(ud.load_run(ud.ROOT, names))
            if rc != 0 or done < len(names):
                status.update(label=f"Analyse incomplète : {done}/{len(names)} stories évaluées (voir le journal)",
                              state="error")
            else:
                status.update(label=f"Analyse terminée : {done}/{len(names)} stories évaluées", state="complete")
        st.session_state["last_run"] = {"app": app, "url": cfg["base_url"], "stories": names}

    last = st.session_state.get("last_run")
    if last:
        render_results(ud.load_run(ud.ROOT, last["stories"]))
        with st.form("save"):
            name = st.text_input("Nom de la démo à enregistrer (pour la rejouer sans connexion)", f"{last['app']}_demo")
            note = st.text_input("Note (facultatif)", "")
            if st.form_submit_button("Enregistrer comme démo"):
                dest = ud.save_snapshot(name, last["app"], last["url"], last["stories"], note)
                st.success(f"Démo enregistrée : {dest} (identifiants de connexion masqués)")


st.title("Story2BDD")
st.caption("Des user stories aux tests automatisés : scénarios Gherkin, steps, exécution, réparation et évaluation.")
page = st.sidebar.radio("Mode", ["Rejouer une démo", "Nouvelle analyse"])
(replay_page if page == "Rejouer une démo" else analysis_page)()