# ChainGuard

**Détection de fraude blockchain explicable, robuste et supervisée comme dans un SOC.**
Projet ENSA Marrakech — « Détection intelligente des fraudes et anomalies Blockchain par IA explicable et analyse comportementale ».

ChainGuard note le risque des contrats et wallets Ethereum ainsi que des transactions Bitcoin du jeu Elliptic. Les analystes peuvent consulter les contributions SHAP dans Streamlit, publier les alertes dans Elasticsearch et suivre les changements de distribution dans Kibana.

```mermaid
flowchart TD
    Ethereum["Contrats et wallets Ethereum"] --> Score["Modèles Ethereum"]
    Elliptic["Transactions Elliptic"] --> Bitcoin["Modèle Bitcoin"]
    Score --> Alert["Alertes"]
    Bitcoin --> Alert
    Alert --> UI["Streamlit et FastAPI"]
    Alert --> Elastic["Elasticsearch et Kibana"]
    Bitcoin --> Drift["Suivi de dérive"]
    Drift --> Elastic
```

## L'équipe et les articles

| Membre | Article IEEE | Apport |
|---|---|---|
| Amira | Chen et al., 2019 — Ponzi par opcodes | Surveillance des nouveaux contrats en direct (latence médiane 8,8 s), API, Docker |
| Sara | Pennella et al., 2025 — X-SPIDE | Évasion par code mort (2 % suffisent), modèle robuste + modèle monotone sous le modèle de menace étudié |
| Aya | Ehsan et al., 2024 — wallets Ethereum | Modèle des wallets, SHAP vs LIME (stabilité top-5 : 0,96 vs 0,60), phrase d'alerte |
| Laila | Nayyer et al., 2023 — stacking Bitcoin | Fuite de données chiffrée (F1 0,827 → 0,997), GNN, dérive (période 43), Elastic/Kibana, plateforme et santé des modèles |

## Démarrage sous Windows

Depuis la racine du projet, avec Python 3.11 et Docker Compose v2.24 ou plus récent.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/platform.txt
Copy-Item .env.example .env
$env:ELLIPTIC_DATA_DIR = 'C:\chemin/vers\elliptic_bitcoin_dataset'
docker compose up -d --build
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

Streamlit est sur `http://localhost:8501`, Kibana sur `http://localhost:5601` et la documentation de l’API sur `http://localhost:8000/docs`. Les services Docker écoutent sur localhost. Renseigner `ETHERSCAN_API_KEY` et `ETH_RPC_URL` dans `.env` pour le scoring Ethereum en direct.

Le dossier Elliptic doit contenir les CSV de caractéristiques, classes et arêtes. Par défaut, ChainGuard les cherche dans `data/raw/elliptic/elliptic_bitcoin_dataset`. Voir [README_M4.md](README_M4.md) pour la préparation des données et [elastic/README_kibana.md](elastic/README_kibana.md) pour la configuration Kibana. Le Docker Compose dans `elastic/` sert au test autonome de M4.

`POST /score` accepte les types `wallet`, `contract` et `btc_tx`. Pour `btc_tx`, le champ `address` contient un identifiant numérique Elliptic. La réponse utilise le format commun `Alert`. Avec `"publish": true` dans la requête, l'API envoie aussi l'alerte dans Elasticsearch ; les boutons Streamlit et le listener publient de la même façon.

## La plateforme (`ui/`)

| Page | Ce qu'on y fait |
|---|---|
| Vue d’ensemble | Point d'entrée : état des services (API, Elasticsearch, clés) et accès rapide |
| Analyse Ethereum | Wallet ou contrat (détecté automatiquement) → verdict, avis des 3 modèles de contrats, explication, envoi dans Kibana |
| Explorateur Bitcoin | Une transaction Elliptic : score, SHAP, phrase d'explication, voisinage dans le graphe |
| Robustesse | Un Ponzi réel + code mort choisi par l'attaque de Sara → quel modèle se fait tromper ? |
| Journal des alertes | Toutes les alertes d'Elasticsearch |
| Dérive des modèles | Détection de dérive **sans label** (taux d'alertes, PSI), vérifiée après coup par le F1 |

## Structure

```
src/common/    format d'alerte, métriques, Elasticsearch      src/engine/   moteur de la plateforme
src/features/  opcodes, features de wallets                    src/attacks/  attaques d'évasion
src/live/      écoute des blocs, Etherscan                     src/xai/      SHAP, texte des alertes
src/models/    modèles wallets                                 src/m4/       Elliptic, seed Kibana
api/           FastAPI (POST /score)                           ui/           plateforme Streamlit
elastic/       Kibana : règle, dashboard, compose de test      notebooks/    expériences de chaque membre
results/       métriques JSON et figures                       tests/        tests hors ligne (pytest)
```

Tests : `python -m pytest tests -q`.


## Évaluation du monitoring

Pour Elliptic, les périodes 1–26 servent de référence PSI et les périodes 27–34 servent à fixer les seuils forts avant le rejeu 35–49. Le PSI des scores et le taux d’alertes couvrent toutes les transactions. Seul le F1 utilise les labels. Les fenêtres de calibration appartiennent à la plage d’entraînement du modèle. Cette calibration est un contrôle historique, avec validation à poursuivre sur un flux indépendant.

Sur le modèle Bitcoin fourni, les alarmes fortes passent de 15 à 8 sur les 15 périodes de test. À la période 43, le F1 tombe à 0 et le PSI des caractéristiques dépasse son seuil calibré (0,933 contre 0,902). Les périodes 37 et 41 déclenchent également une alarme forte, avec des F1 de 0,757 et 0,894. Une alarme de dérive justifie donc une investigation, même lorsque la performance reste bonne.
