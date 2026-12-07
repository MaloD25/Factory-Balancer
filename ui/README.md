# Interface Streamlit

Depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

`app.py` initialise l’état et la navigation. `pages.py` relie les six pages aux opérations métier. `workflow.py` transforme les saisies et invalide les résultats quand le scénario change. `views.py` prépare les tableaux et les graphes DOT rendus par Streamlit.
