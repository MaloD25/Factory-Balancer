# Interface Streamlit

Depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

`app.py` initialise les scénarios et la navigation. `pages.py` contient Accueil, Optimisation et Performances. `workflow.py` applique les réglages et appelle le solveur et le vérificateur. `views.py` prépare les libellés, les tableaux et le graphe.
