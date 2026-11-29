# Modèle de menace — Évasion des détecteurs de fraude ChainGuard (Membre 2)

## 1. Contexte et cible
ChainGuard score chaque nouveau smart contract au moment de son déploiement
(`src/live/listener.py`) avec un modèle entraîné sur les fréquences d'opcodes
du runtime bytecode. Un fraudeur cherche à déployer un contrat Ponzi
fonctionnel qui ne déclenche pas d'alerte.

| Cible | Modèle | Entrée | Pourquoi |
|---|---|---|---|
| Principale | `contract-lgbm-code-v1` | 76 fréquences `op_*` | Seul modèle actif au déploiement |
| Secondaire | `wallet-xgb-v1` (Aya) | Agrégats de transactions d'un wallet | Évaluer la robustesse des modèles comportementaux |

## 2. Objectif de l'attaquant
Évasion à l'inférence : obtenir un score $p < 0{,}5$ (seuil de `listener.py`)
pour un contrat réellement frauduleux, sans changer son comportement.
Hors périmètre : empoisonnement des données d'entraînement, vol du modèle,
déni de service sur l'API.

## 3. Connaissances de l'attaquant
- **Boîte noire** : il peut soumettre un bytecode et observer le score
  (exposé par l'API `POST /score`, ou reproduit sur un réseau de test).
- Il ne connaît ni les paramètres du modèle, ni ses features exactes,
  ni ses données d'entraînement.
- Hypothèse pessimiste pour le défenseur : nombre de requêtes illimité.

## 4. Capacités
### Contrats
- Il contrôle entièrement le bytecode qu'il déploie.
- Il peut ajouter du **code inatteignable** après la fin du code exécutable :
  jamais exécuté, mais compté par le désassemblage linéaire
  (`opcode_features` → `pyevmasm.disassemble_all`).
- Deux niveaux d'attaquant :
  - **A1 – restreint** : n'ajoute que des opcodes « neutres »
    (`JUMPDEST, POP, PUSH, DUP, SWAP, ADD, MLOAD`) ;
  - **A2 – réaliste** : ajoute n'importe lequel des 76 opcodes, puisqu'aucun
    n'est exécuté dans une zone inatteignable.

### Wallets
- Il peut émettre de nouvelles transactions depuis le wallet frauduleux :
  envois leurres de faible montant ($\varepsilon = 10^{-4}$ ETH) vers de
  nouvelles adresses, et étalement de son activité dans le temps.
  - Le budget est défini sur le nombre total de transactions (envois + réceptions),
  car la médiane des envois chez les fraudeurs est de 1.
- Ces attaques sont heuristiques (non guidées par le modèle) : elles donnent une
  borne optimiste de la robustesse.

## 5. Contraintes
- **Ajout uniquement** : la blockchain est immuable. L'attaquant ne peut ni
  retirer d'instructions de son code frauduleux, ni effacer des transactions.
  Retirer des opcodes « suspects » casserait la logique du Ponzi.
- **Préservation du comportement** : le code ajouté n'est jamais atteint.
- **Taille maximale** : 24 576 octets de code (EIP-170).
- **Cohérence des features** : toute modification est appliquée au niveau des
  comptes d'opcodes ou des transactions, puis les features sont recalculées
  (fréquences renormalisées pour que $\sum_i f_i = 1$, agrégats recalculés).
  On ne modifie jamais une feature isolément.

## 6. Coût et budget
- **Budget** $b$ = proportion d'éléments ajoutés :
  $k = b \cdot N$ instructions (contrats) ou $k = b \cdot n$ transactions (wallets).
- **Coût réel** :
  - contrats : 200 gas par octet de code déployé ;
  - wallets : 21 000 gas par transaction, plus $\varepsilon$ ETH envoyés.
- Budgets évalués : $b \in \{0;\ 0{,}05;\ 0{,}10;\ 0{,}20;\ 0{,}50\}$.

## 7. Protocole d'évaluation
- On attaque **tous les Ponzi du jeu de test** (176 contrats), y compris ceux
  déjà ratés à $b = 0$.
- Métrique : recall sur les versions attaquées, tracé en fonction de $b$.
- Résultat clé : **budget critique** $b^*$, à partir duquel le recall < 0,5.
- Toute défense est évaluée par **attaque adaptative** : l'attaque est
  relancée contre le modèle défendu lui-même.

## 8. Hypothèses issues de l'analyse (semaine 1)
- Les opcodes « suspects » de l'article ne sont pas tous plus fréquents chez
  les Ponzi : `CALLDATALOAD`, `SUB` et `GAS` sont **plus rares**. Diluer
  uniformément ne suffit donc pas ; c'est le **choix** de l'opcode ajouté qui
  déplace le score.
- SHAP indique les leviers probables : augmenter `CALLDATALOAD`, `GAS`, `AND`,
  `SHA3` (rouge à gauche dans le beeswarm), diluer `SLOAD`, `MUL`,
  `RETURNDATASIZE`.
- **Attendu** : A2 sera nettement plus efficace que A1.

## 9. Limites
- Un attaquant réel serait aussi contraint par l'apparence du contrat pour ses
  victimes (code source vérifié sur Etherscan) ; on ne modélise pas cet aspect.
- Les comptes d'opcodes sont simulés à partir des features, sans redéployer
  de bytecode réel. Une vérification ponctuelle sur bytecode réel sera faite
  pour la démo.