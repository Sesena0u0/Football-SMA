# Rapport — Football multi-agent

> **À compléter / ajuster** : ce document est une base de rapport de 8–12 pages.
> Les résultats chiffrés se trouvent dans `results/RESULTATS.md`, `results/aggregate.csv`
> et `results/SCENARIOS.md` après exécution des commandes indiquées en annexe.

**Auteur :** Sesena — [github.com/sesena0u0](https://github.com/sesena0u0) · **Master 2 Informatique — Systèmes Multi-Agents** · **2025–2026**

---

## 1. Introduction et objectifs

Ce projet construit un système multi-agent de football en Python/Mesa en suivant
une progression cumulative : agent réactif (TP0), architecture explicite (TP1),
BDI (TP2), planification (TP3), communication (TP4), apprentissage par
renforcement (TP5), puis intégration hybride (TP6).

L'objectif n'est pas de reproduire fidèlement les règles du football, mais de
rendre **observables, explicables et comparables** les mécanismes de décision :
perception locale, croyances, désirs, intentions, plans, messages, apprentissage.
Le terrain est continu, chaque action dure un tick, le ballon reste un objet
physique libre et le porteur le pousse par touches (il n'est plus collé).

## 2. Modèle de jeu

- Terrain 800 × 500, deux buts de 160 unités de haut.
- Deux équipes de cinq joueurs : `GK, DEF, DEF, MID, FWD`.
- Red attaque vers la droite, Blue vers la gauche.
- Perception locale : position du ballon, porteur, adversaire le plus proche,
  coéquipier le plus utile, zone, distance au but.
- Chaque joueur possède des attributs (0–100) : vitesse, force, technique,
  passe courte/longue, vision, finition, puissance de tir, composure, défense,
  réflexes/handling/diving pour le gardien.
- La vitesse d'une passe ou d'un tir est calculée à partir de ces attributs et de
  la physique du ballon (masse, friction, rebond, vitesse maximale), pas d'une
  constante globale.
- Le ballon n'est pas collé au joueur : il est poussé par touches, peut lui
  échapper, et la réception dépend de `first_touch`.
- Les déplacements sont inertiels : accélération, décélération et rotation
  limitée ; un joueur ne peut pas faire un demi-tour instantané.
- Le gardien a des états `READY`, `DIVE`, `GET_UP`, `HOLD` ; il peut sortir,
  capter à la main, plonger latéralement, parer ou dégager.
- Possession : un joueur capture le ballon s'il est le plus proche dans un rayon
  de contrôle ; le ballon n'est pas collé, il est poussé par touches.
- Passe/tir : le ballon est libéré avec une vitesse et une friction ; il peut
  être intercepté.
- But : franchissement de la ligne dans la lucarne, puis remise en jeu.

**Choix justifié.** Le modèle reste volontairement simple pour que les
mécanismes SMA ne soient pas noyés dans la physique. La possession explicite est
le minimum nécessaire pour observer passes, pertes de balle et récompenses.

Le nombre de joueurs, leurs rôles, positions et vitesses, ainsi que les vitesses
de passe et de tir sont configurables dans un fichier JSON (voir
`config/README.md`). Cela permet de passer de 3v3 à 7v7, de ralentir le jeu ou de
tester une organisation tactique différente sans modifier le code.

## 3. Architecture du joueur

Le joueur est un orchestrateur, pas un bloc monolithique :

```
perception → révision des croyances → messages → urgence réactive
→ désirs/intention (BDI) → planification → évaluation tactique
→ choix (règles ou Q) → exécution → trace
```

L'évaluation tactique (`tactics.py`) compare, avant de décider, la qualité du
tir (xG/angle/défenseurs), de chaque passe (ligne, ouverture, progression) et du
dribble (espace, pression). C'est ce qui évite de tirer systématiquement dans un
mur de défenseurs ou d'ignorer un coéquipier libre.

Le diagramme complet est dans `docs/ARCHITECTURE.md`. Les modules sont séparés :

| Module | Responsabilité |
|---|---|
| `agents.py` | orchestrateur, actions, intentions, trace |
| `attributes.py` | attributs physiques, techniques, mentaux et gardien |
| `movement.py` | accélération, décélération, rotation limitée |
| `duels.py` | contacts, poussées, ballon libre |
| `behaviours.py` | automate, subsomption, règles de production |
| `kick.py` | vitesse et précision des passes/tirs selon le joueur |
| `goalkeeper.py` | états et décisions du gardien |
| `tactics.py` | xG, lignes de passe, dribble, pressing, marquage |
| `beliefs.py` | croyances typées et révision |
| `planning.py` | actions symboliques, BFS, plans multi-agents |
| `messages.py` | performatifs et bus différé |
| `learning.py` | Q-learning tabulaire |
| `model.py` | environnement, possession, buts, métriques |
| `sprites.py` | chargement, recolorisation et cache des sprites pixel art |
| `viewer.py` | rendu pygame, sans logique de jeu |

L'arbitrage suit l'ordre du sujet : urgence réactive > intention BDI >
planification > communication > apprentissage.

## 4. TP0 — Agent réactif

L'automate possède quatre états :

- `CHASE` : ballon libre, aller au ballon ;
- `ATTACK` : le joueur porte le ballon, progresser / tirer ;
- `SUPPORT` : un coéquipier porte le ballon, se placer en soutien ;
- `DEFEND` : l'adversaire porte le ballon, rejoindre la zone défensive.

Les tests `tests/test_fsm.py` vérifient les quatre transitions. L'automate seul
devient vite insuffisant dès qu'il faut choisir entre tirer, passer, dribbler,
attendre ou demander de l'information : le nombre d'états explose (par exemple
`ATTACK_SHOOT`, `ATTACK_PASS_PRESSED`, `ATTACK_DRIBBLE_WIDE`, etc.).

## 5. TP1 — Architecture, subsomption et règles

La couche réactive de subsomption possède quatre priorités :

1. urgence défensive devant son but ;
2. protection du ballon sous pression ;
3. évitement de collision ;
4. déplacement de base / décision délibérative.

Les règles de production ont une priorité explicite : `gk_clear` (98),
`shoot_if_good` (100), `pass_if_better` (92), `pass_if_pressed` (84),
`dribble_forward` (70), `chase_loose_ball` (60), `defend_opponent` (55),
`support_teammate` (50), `maintain_shape` (45), `hold_position` (0). Le conflit
`shoot_if_good` / `pass_if_pressed` est résolu par la priorité 100 > 84. Les
conditions ne sont plus des seuils de distance bruts : elles utilisent
l'évaluation tactique (xG, ligne de passe, défenseurs dans le cône).

La **discipline de poste** complète cette architecture : `chaser_ids` désigne un
seul joueur (deux en urgence défensive) pour chasser le ballon libre ; les autres
reçoivent `MAINTAIN_SHAPE` et rejoignent leur zone. En défense, le pressing est
réservé au joueur le plus proche ; les défenseurs restent dans leur tiers et les
attaquants conservent une position haute. Un défenseur peut néanmoins monter
jusqu'à ~46 % du terrain quand son équipe attaque.

## 6. TP2 — BDI

Chaque croyance contient une valeur, une source, un tick et une confiance. La
révision applique : confiance supérieure gagne ; à confiance égale, récence
gagne. Le scénario B montre qu'une perception fiable `(40,20)` résiste à un
message ancien peu fiable `(35,20)`, puis est remplacée si le message devient
plus récent et plus fiable.

Désirs : `SCORE`, `KEEP_POSSESSION`, `PROGRESS` pour le porteur ;
`RECOVER_BALL`, `PROTECT_GOAL` pour la récupération ; `OFFER_SUPPORT`,
`CREATE_SPACE` pour le soutien. Une utilité dépend du rôle, de la zone, de la
pression et de la distance au but.

Engagement retenu : **simple** — l'intention est maintenue tant qu'elle reste
possible et non accomplie ; elle est abandonnée si elle devient impossible
(compteur `intentions_abandoned`), et remplacée si elle est accomplie. Le
scénario C illustre le maintien de l'intention `SCORE` alors que le plan de
passe est invalidé.

## 7. TP3 — Planification

L'état symbolique est `(HAS_BALL, zone, MATE_FREE)`. Les actions
`DRIBBLE_FORWARD`, `PASS_FORWARD`, `RUN_INTO_SPACE`, `SHOOT` sont décrites par
préconditions/effets. Le planificateur BFS produit par exemple
`[DRIBBLE_FORWARD, SHOOT]` depuis le milieu de terrain.

L'exécution est en **boucle fermée** : un plan est recalculé si une précondition
devient fausse (coéquipier marqué, ballon perdu) ou si la pression impose une
passe. Les tests vérifient qu'un plan respecte ses préconditions et atteint le
but, et que deux actions incompatibles sont détectées (`same_actor`,
`same_target`, `same_zone`) puis ordonnancées.

La planification multi-agent est représentée par `PlannedAction` et utilisée
lors d'une coordination : course du receveur, passe, tir.

## 8. TP4 — Communication

Le bus est **différé** : un message envoyé au tick `t` est livré au tick `t+1`,
ce qui évite les artefacts d'ordre. Les performatifs sont `INFORM`, `REQUEST`,
`PROPOSE`, `CONFIRM`.

Protocole observé :

1. le porteur envoie `REQUEST RUN_INTO_SPACE` à un coéquipier ;
2. le coéquipier vérifie `can_do` (pas de forte pression) et répond `CONFIRM` ;
3. le porteur s'engage et planifie la passe vers ce coéquipier ;
4. si le coéquipier est marqué avant la passe, il envoie `INFORM I_AM_MARKED` ;
5. le porteur révise ses croyances, invalide le plan et replanifie.

Les tests vérifient qu'un message modifie une croyance, qu'une requête est
refusée sous pression, qu'une confirmation crée un engagement et qu'une
information invalide le plan.

## 9. TP5 — Apprentissage

État discrétisé : `(zone, pression, possession, coéquipier libre, ligne de passe
ouverte, qualité de tir, défenseurs proches)`. Actions du porteur : `PASS`,
`DRIBBLE`, `SHOOT`. La mise à jour est celle du Q-learning tabulaire, avec
`α = 0.2`, `γ = 0.95`, `ε` décroissant de 0.5 à 0.05 pendant l'entraînement.

Les récompenses sont celles du sujet : +20 but, +3 passe progressive, +1 passe
réussie neutre, +2 entrée en zone de tir, −6 perte de balle, −3 tir lointain.
Des termes tactiques ont été ajoutés et sont justifiés : +2 pour une passe clé
(receveur en bonne position de tir), −2 pour un mauvais tir (xG faible), +1.5
pour un tacle réussi (récompense d'équipe). Les événements créditent l'état et
l'action stockés au moment de l'action, pour éviter un crédit différé erroné.

Le scénario D compare une récompense « mauvaise » (passe réussie +6, aucune
récompense de progression, aucun but) à la récompense du sujet. Sur 6 épisodes de
800 ticks, la version « mauvaise » effectue **452 passes** (402 réussies) pour
**6 buts**, alors que la version correcte effectue **387 passes** (343 réussies)
pour **9 buts**, avec un meilleur taux de passes progressives (23.0 % contre
20.1 %). La version « mauvaise » privilégie donc la circulation au détriment de
la finition : c'est le mauvais raccourci pédagogique attendu. Ce résultat illustre
le problème de spécification de la récompense.

## 10. TP6 — Hybride et protocole expérimental

L'hybride combine les modules avec l'arbitrage décrit en section 3. Le
Q-learning ne s'applique qu'au porteur, les autres joueurs restant réactifs/BDI.

Protocole :

- quatre configurations : `reactive`, `bdi`, `bdi_plan`, `hybrid` ;
- **mêmes graines** d'évaluation pour les quatre ;
- 30 épisodes d'évaluation par configuration (600 ticks par match) ;
- 20 épisodes d'entraînement pour l'hybride, puis évaluation avec
  `learning=False`, `epsilon=0` ;
- métriques macro et micro agrégées (moyenne, écart-type).

Commande :

```bash
python -m football_sma.experiments --episodes 30 --train-episodes 40
```

## 11. Résultats

> Remplir ce tableau à partir de `results/RESULTATS.md` / `results/aggregate.csv`.

| Configuration | Buts | Tirs | xG moyen | Passes | Réussite | Possession Red | Interceptions | Tackles | Pertes | Replans | Messages | Récompense |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RÉACTIF | 0.13 | 0.10 | 0.018 | 29.63 | 0.86 | 16.89 % | 3.07 | 0.13 | 3.20 | 0.00 | 0.00 | 27.47 |
| BDI | 0.17 | 0.03 | 0.005 | 53.07 | 0.90 | 7.48 % | 4.23 | 1.27 | 5.50 | 0.00 | 0.00 | 47.27 |
| BDI+PLAN | 1.73 | 1.60 | 0.063 | 17.20 | 0.81 | 21.50 % | 2.37 | 0.40 | 2.77 | 22.83 | 0.00 | 69.63 |
| HYBRIDE | **2.47** | **2.43** | **0.086** | 46.30 | **0.92** | 8.54 % | 2.63 | **1.63** | 4.27 | 2.23 | 5.47 | **126.38** |

*(30 épisodes par configuration, 600 ticks par match, mêmes graines ; moyenne par match.)*

Observations :

- **RÉACTIF** : très peu de tirs (0.10) et de buts (0.13). Les règles réactives
  conservent le ballon mais ne créent presque aucune occasion ; c'est la limite
  d'une architecture sans intention ni planification.
- **BDI** : malgré 53 passes et 90 % de réussite, seulement 0.17 but et 0.03 tir.
  Les désirs ne suffisent pas si la progression et la finition ne sont pas
  planifiées : la possession ne se transforme pas en danger.
- **BDI+PLAN** : 1.73 but et 1.60 tir, avec 22.8 replans par match. La
  planification apporte la progression et la finition, au prix d'un jeu plus
  direct et de moins de possession.
- **HYBRIDE** : meilleur bilan (2.47 buts, 2.43 tirs, 92 % de passes réussies,
  1.63 tackles, récompense 126.4). L'apprentissage + la coordination + la
  discipline de poste donnent l'attaque la plus efficace.

Nuance : la possession Red est faible pour BDI/HYBRIDE, car le jeu est plus
direct et le ballon est souvent en transition. Cela montre encore qu'un seul
indicateur ne suffit pas : il faut lire buts, xG, tirs, pertes et récompense
ensemble. C'est exactement la question 13 du sujet.

Entraînement hybride : la récompense par épisode reste élevée (de 24.5 à 165.0 ;
dernier épisode : +165, 4 buts). Les mises à jour Q diminuent (63 au premier
épisode, 49 au dernier), ce qui indique une convergence progressive de la table.
Voir `results/training_curve.png` et `results/training_curve.csv`.

## 12. Scénarios guidés

Les scénarios A → D sont exécutés par :

```bash
python -m football_sma.scenarios
```

- **A — pression sur le porteur** : `pressure=HIGH`, désir `KEEP_POSSESSION`,
  protection réactive (`PROTECT_BALL`), règle `pass_if_pressed -> PASS` ; l'état
  courant n'a pas de valeur Q (état rare), donc la politique apprise retombe sur
  la décision BDI/plan (`PASS`). C'est une illustration de la sparsité de la
  table Q : les états non visités doivent avoir un fallback explicite.
- **B — information contradictoire** : la perception fiable gagne sur un message
  ancien peu fiable ; l'inversion de confiance renverse la croyance.
- **C — plan impossible** : `INFORM I_AM_MARKED` invalide le plan, l'intention
  `SCORE` est conservée, un nouveau plan est produit.
- **D — mauvais raccourci** : 452 passes / 6 buts avec la mauvaise récompense,
  contre 387 passes / 9 buts avec la récompense du sujet.

## 13. Discussion et limites

- **Réalisme** : pas de hors-jeu, fautes, touches, corners ; physique simplifiée.
- **Perception** : locale et bruitée uniquement par la révision de croyances ;
  pas de vision partielle géométrique.
- **Planification** : état symbolique à quatre attributs, BFS de profondeur
  limitée ; pas de planification probabiliste.
- **Apprentissage** : Q tabulaire, état discrétisé ; perte d'information
  volontaire (positions continues, vitesses, angles).
- **Récompense** : toute fonction de récompense est une spécification ; le
  scénario D montre qu'une mauvaise spécification produit un comportement
  absurde mais numériquement efficace.
- **Émergence** : la possession, les passages et les replacements collectifs
  résultent des décisions locales ; aucune règle centrale ne les impose.

## 14. Conclusion

Le projet couvre toute la progression TP0 → TP6 avec un seul code, des modules
séparés, des tests, des traces explicatives et un protocole expérimental
reproductible. Les mécanismes BDI, planification, communication et apprentissage
sont observables et comparables sur les mêmes graines.

## 15. Annexes

### A. Commandes

```bash
python -m pytest -q
python main.py --mode hybrid --trace
python -m football_sma.experiments --episodes 30 --train-episodes 40
python -m football_sma.scenarios
```

### B. Exemple de trace

Voir `results/trace_hybrid_<seed>.jsonl` (généré par `--trace`) et
`docs/ARCHITECTURE.md` section 9.

### C. Réponses courtes aux questions de synthèse du sujet

1. Architecture retenue : hybride modulaire (réactif + BDI + plan + communication
   + Q-learning), pour cumuler les capacités sans mélanger les responsabilités.
2. Automate : états finis, pas de mémoire du monde ; BDI : croyances révisables,
   désirs, intentions et engagement.
3. Croyances perçues : ballon, adversaire proche, zone ; déduites : meilleur
   coéquipier, distance au but ; reçues : informations des coéquipiers.
4. Contradiction : confiance puis récence (section 6).
5. Désirs candidats : `SCORE`, `KEEP_POSSESSION`, `PROGRESS` pour le porteur ;
   `RECOVER_BALL`, `PROTECT_GOAL` à la récupération.
6. Intention maintenue si possible et non accomplie ; satisfaite si son but est
   vrai ; abandonnée si impossible.
7. Exemple : `PASS_FORWARD`, pré `HAS_BALL ∧ MATE_FREE`, effet
   `BALL_ADVANCED ∧ ¬BALL_MIDDLE`.
8. Plan boucle ouverte inadéquat : passe prévue vers un coéquipier qui est
   marqué avant la passe (scénario C).
9. Communication : `INFORM` modifie les croyances et peut invalider un plan ;
   `CONFIRM` crée un engagement de passe.
10. État RL : `(zone, pression, possession, coéquipier libre, ligne de passe
    ouverte, qualité de tir, défenseurs proches)` ; on perd les positions
    continues, les vitesses et les angles exacts.
11. Oui : récompenser les passes sans progression produit des passes latérales
    (scénario D).
12. Comportements collectifs : soutien, pressing, circulation du ballon,
    replacement défensif.
13. HYBRIDE est la plus robuste globalement (buts, tirs, récompense), BDI+PLAN
    suit ; RÉACTIF et BDI conservent le ballon mais créent très peu. Le choix
    doit être justifié par les mesures (buts, pertes, replans, variance), pas par
    l'impression visuelle.
