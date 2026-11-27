# Sujet — Football multi-agent (ESMIA Innovation, M2 SMA)

> Synthèse fidèle du PDF `docs/sujet.pdf` (43 pages). Sert de référence de travail :
> plus besoin de relire le PDF pour suivre le projet.

**Titre :** TP guidés et progressifs — Football multi-agent
**Sous-titre :** Architecture d'agents · BDI · Planification · Apprentissage
**Niveau :** Master 2 Informatique — Systèmes Multi-Agents
**Plateforme :** Python / Mesa, espace continu
**Organisation :** individuel ou binôme
**Enseignant :** Fabrice RAZAFINDRIABE — 2025/2026

---

## 1. Finalité et logique pédagogique

Un **seul** prototype de football évolue progressivement. Chaque étape ajoute une
capacité cognitive ou organisationnelle, sans remplacer les précédentes : la logique
est **cumulative**.

Progression :

| Étape | Capacité ajoutée | Produit observable |
|---|---|---|
| TP0 | Agent réactif minimal | boucle perception → action fonctionnelle |
| TP1 | Architecture explicite | séparation perception / état interne / décision / exécution |
| TP2 | Raisonnement BDI | croyances, désirs, intentions, engagements |
| TP3 | Planification | séquence d'actions pour réaliser un but |
| TP4 | Communication et coordination | décisions locales influencées par les coéquipiers |
| TP5 | Apprentissage par renforcement | politique adaptée par l'expérience |
| TP6 | Intégration hybride | réactif + BDI + planification + apprentissage |

Ancrage cours : architectures d'agents (automate, horizontale, subsomption, règles de
production, BDI, communication), raisonnement (croyances, TMS/ATMS, révision),
planification (états, actions, pré/postconditions, recherche, multi-agent),
apprentissage (Q-learning, exploration/exploitation), émergence et modélisation.

---

## 2. Socle commun : modèle de football simplifié

Hypothèses :

- terrain rectangulaire **continu** ;
- deux équipes ;
- chaque joueur a une position `(x, y)`, une équipe, un rôle, et éventuellement le ballon ;
- le joueur ne perçoit qu'un **voisinage local** ;
- une action dure **un pas** de simulation ;
- dans la version minimale, le ballon est **attaché au porteur** ;
- les règles physiques exactes ne sont pas l'objectif ;
- on doit pouvoir **expliquer** pourquoi un joueur a choisi une action.

Arborescence recommandée par le sujet :

```
football_sma/
  model.py        # environnement et orchestration
  agents.py       # PlayerAgent et architectures
  beliefs.py      # croyances et révision
  planning.py     # actions symboliques et planificateur
  learning.py     # Q-learning / politique
  messages.py     # messages inter-agents
  experiments.py  # scénarios et mesures
  main.py
  README.md
```

Interface minimale du joueur :

```python
class PlayerAgent:
    def perceive(self): ...          # observe localement
    def revise_beliefs(self): ...    # met à jour l'état interne
    def deliberate(self): ...        # buts / intentions / plan
    def communicate(self): ...       # échange avec les autres agents
    def act(self): ...               # exécute l'action retenue
    def learn(self, transition): ... # met à jour la politique
```

---

## 3. TP0 — Agent réactif de référence

Automate d'états finis `Q`, entrées/sorties, fonction de transition.
États : **CHASE, ATTACK, SUPPORT, DEFEND**.

Transition :

```python
if self.has_ball:              state = "ATTACK"
elif ball_owner is None:       state = "CHASE"
elif ball_owner.team == team:  state = "SUPPORT"
else:                          state = "DEFEND"
```

Action par état : CHASE → aller au ballon ; ATTACK → aller au but adverse ;
SUPPORT → se placer en soutien ; DEFEND → zone défensive.

Tests à réussir :

- [ ] un joueur sans porteur court vers le ballon ;
- [ ] le porteur avance vers le but adverse ;
- [ ] un coéquipier du porteur se place en soutien ;
- [ ] après perte de balle, l'équipe repasse en défense.

Questions : pourquoi l'automate explose-t-il s'il faut choisir entre tirer, passer,
dribbler, attendre, demander de l'information ? Donner deux situations d'explosion.

---

## 4. TP1 — Véritable architecture d'agent

Objectifs : séparer les fonctions internes, distinguer réaction immédiate et décision
élaborée, comparer architecture horizontale, subsomption, règles de production.

Architecture horizontale : perception → modèle de l'environnement → génération de plans
→ exécution.

Cycle explicite :

```python
percept = self.perceive()
self.update_world_model(percept)
urgent = self.reactive_layer()
if urgent is not None:
    self.execute(urgent); return
self.execute(self.deliberative_layer())
```

Subsomption (priorités) :
1. déplacement de base ;
2. éviter collision / sortie de terrain ;
3. protéger le ballon sous pression ;
4. urgence défensive devant le but.

Règles de production : mémoire de travail + règles `condition ⇒ action` + stratégie de
résolution de conflit (priorités). Exemples : `shoot_if_close` (100),
`pass_if_pressed` (80), `dribble_forward` (20).

Tests :

- [ ] montrer un tick où la couche réactive inhibe la couche délibérative ;
- [ ] montrer un conflit entre deux règles et expliquer la priorité ;
- [ ] comparer la lisibilité avant/après séparation.

Livrable intermédiaire : diagramme d'architecture du joueur + extrait de journal
`perception → module actif → décision → action`.

---

## 5. TP2 — Agent BDI

- **Croyances (B)** : ce que l'agent tient pour vrai, incomplet et révisable.
- **Désirs (D)** : états futurs souhaités, buts candidats.
- **Intentions (I)** : buts auxquels l'agent s'engage et qu'il poursuit.

Types de croyances :

| Type | Exemples football |
|---|---|
| environnementale | position ballon, distance au but, zone, limites |
| relationnelle | coéquipier libre, adversaire proche, porteur estimé |
| sociale/organisationnelle | rôle, règle de pressing, formation, zone |
| personnelle | fatigue simulée, rôle courant, dernière action, confiance |

Structure : `Belief(value, source, tick, confidence)`.

Révision (inspirée TMS/ATMS, sans TMS complet) :
- conserver le maximum de croyances compatibles ;
- changer le minimum nécessaire ;
- maintenir la cohérence.

Politique simple : une information **plus fiable** est acceptée ; à confiance égale,
l'information **la plus récente** gagne. Contradiction guidée : perception du ballon en
`(40, 20)` vs message ancien disant `(35, 20)` ; expliquer le choix.

Désirs typiques :
- porteur : `SCORE`, `KEEP_POSSESSION`, `PROGRESS` ;
- ballon libre : `RECOVER_BALL` ;
- coéquipier porteur : `OFFER_SUPPORT`, `CREATE_SPACE` ;
- adversaire porteur : `RECOVER_BALL`, `PROTECT_GOAL`.

Engagements :
- aveugle : poursuivre jusqu'à croire l'intention accomplie ;
- simple : poursuivre tant que l'intention reste réalisable ;
- ouvert : poursuivre tant que le but reste pertinent.

Cycle BDI : perception → révision → désirs → options → délibération → mise à jour des
intentions → sélection d'action → exécution → nettoyage des intentions
(accomplies / impossibles).

Tests :

- [ ] afficher B, D et I pour un même joueur pendant 5 ticks ;
- [ ] montrer une croyance révisée ;
- [ ] montrer un désir non retenu comme intention ;
- [ ] montrer une intention abandonnée car impossible.

Question : « je veux marquer » = croyance, désir ou intention ? Et « je vais faire une
passe à A7 pour progresser » ? Justifier par l'engagement.

---

## 6. TP3 — Planification

Formalisation : espace d'états `X`, actions applicables `U(x)`, transition
`T : X × U → X`. Plan en boucle ouverte = séquence ; stratégie en boucle fermée =
choix selon l'état observé. État symbolique de départ :
`(zone du ballon, porteur, pression, coéquipier libre)`.

Actions par préconditions / effets :

```python
@dataclass(frozen=True)
class ActionSchema:
    name: str
    preconditions: frozenset
    add_effects: frozenset
    del_effects: frozenset
```

Exemple : `PASS_FORWARD` pré `{HAS_BALL, MATE_FREE}`, ajoute
`{BALL_IN_ADVANCED_ZONE}`, supprime `{BALL_IN_MIDDLE_ZONE}`.

Attaque courte : ballon au milieu, but symbolique `SHOT_CREATED`, actions
`DRIBBLE_FORWARD`, `PASS_FORWARD`, `RUN_INTO_SPACE`, `SHOOT`. Recherche en largeur (BFS)
dans l'espace des états.

Boucle ouverte vs fermée :

| | Boucle ouverte | Boucle fermée |
|---|---|---|
| principe | exécuter une séquence prévue | choisir selon l'état observé |
| football | passe → course → tir | si passe interceptée, défendre/replanifier |
| avantage | simple | robuste aux changements |
| limite | fragile aux imprévus | coûteuse en perception/décision |

Planification multi-agent : exécutant des actions, allocation selon savoir-faire,
négociation, conflits temporels, conflits de ressources, synchronisation.
`PlannedAction(actor_id, name, target_id, earliest_tick)`.

Tests :

- [ ] le plan respecte toutes les préconditions ;
- [ ] le but est vrai dans l'état final ;
- [ ] un changement d'environnement provoque un replan ;
- [ ] deux joueurs ne reçoivent pas simultanément la même tâche incompatible.

Travail guidé : faire échouer le plan en donnant la même zone de réception à deux
joueurs, ajouter la détection de conflit, puis ordonnancer ou réallouer.

---

## 7. TP4 — Communication et coordination

Trois modes : partage d'information, messages explicites point à point / diffusion,
communication indirecte par l'environnement. On privilégie les messages explicites.

Message :

```python
@dataclass
class Message:
    sender_id: int
    receiver_id: int | None
    performative: str   # INFORM, REQUEST, PROPOSE, CONFIRM
    content: str
    payload: dict
    tick: int
```

| Performatif | Sens | Exemple |
|---|---|---|
| INFORM | partager une croyance | « zone droite libre » |
| REQUEST | demander une action | « fais une course en profondeur » |
| PROPOSE | proposer une action/allocation | « je peux recevoir en zone 3 » |
| CONFIRM | créer un engagement coordonné | « passe prévue au tick 24 » |

Mini-protocole guidé :
1. A1 a l'intention `CREATE_SHOT` ;
2. A1 envoie `REQUEST` à A2 pour une course ;
3. A2 vérifie ses croyances, accepte, répond `CONFIRM` ;
4. A1 planifie la passe seulement après confirmation ;
5. si A2 est marqué avant la passe, il envoie `INFORM` ;
6. A1 révise ses croyances et replanifie.

Tests :

- [ ] le message reçu modifie au moins une croyance ;
- [ ] une requête peut être refusée si ses préconditions sont fausses ;
- [ ] une confirmation produit un engagement observable ;
- [ ] une information nouvelle peut invalider le plan courant.

---

## 8. TP5 — Apprentissage par renforcement

De la planification avec modèle (transitions `P(y|u,x)`, rendement `r(x,u)`) à
l'apprentissage sans modèle complet : `Q(x,u) = qualité attendue de u dans x`,
politique gloutonne `π(x) = argmax Q(x,u)`.

État discrétisé : `(zone, pression, possession, coéquipier libre)`, ex.
`("ATTACKING", "HIGH", True, True)`.

Actions quand le joueur possède le ballon : `U(x) = {PASS, DRIBBLE, SHOOT}`.

Récompenses :

| Événement | Récompense |
|---|---|
| but marqué | +20 |
| passe réussie qui progresse | +3 |
| entrée en zone de tir | +2 |
| perte de balle | −6 |
| tir très lointain raté | −3 |
| action neutre | 0 |

Mise à jour :

```
Q(s,a) ← Q(s,a) + α [ r + γ max_a' Q(s',a') − Q(s,a) ]
```

Exploration : `ε = 0`, `ε = 0.2`, `ε` décroissant de 0.5 à 0.05. Pour chaque
configuration, mesurer : récompense moyenne, taux de perte de balle, proportions de
PASS / DRIBBLE / SHOOT.

Tests :

- [ ] les valeurs Q changent après une récompense non nulle ;
- [ ] une même situation peut conduire à plusieurs actions en exploration ;
- [ ] après entraînement, la distribution d'actions diffère de l'initiale ;
- [ ] performances comparées sur des épisodes d'évaluation séparés, sans apprentissage.

Question : une équipe obtient plus de récompense mais marque moins de buts — deux
explications possibles (fonction de récompense, indicateurs).

---

## 9. TP6 — Architecture hybride

Articuler réaction, croyances, BDI, planification, communication, apprentissage, sans
tout mélanger dans une seule fonction.

Règle d'arbitrage :
1. **urgence réactive** : intercepter, éviter collision, ne pas sortir du terrain ;
2. **intention BDI** : choisir ce qui doit être poursuivi ;
3. **planification** : si l'intention nécessite plusieurs actions, générer un plan ;
4. **communication** : compléter les croyances, négocier, synchroniser ;
5. **apprentissage** : ajuster la préférence entre actions/plans concurrents.

Orchestrateur : perception → révision → messages → couche réactive → BDI →
planification → actions candidates → choix → état avant → exécution → état après →
récompense → mise à jour Q.

Configurations comparées :

| Configuration | Composants actifs |
|---|---|
| RÉACTIF | automate + couche réactive |
| BDI | réactif + croyances + désirs + intentions |
| BDI+PLAN | BDI + planification déterministe + replanification |
| HYBRIDE | BDI + planification + communication + Q-learning |

Protocole : au moins **30 épisodes par configuration** avec les **mêmes graines** ;
ne pas conclure sur un seul match ; séparer épisodes d'entraînement et d'évaluation.

---

## 10. Indicateurs micro / macro

Micro : intention courante par joueur, règle/module déclencheur, nombre de révisions de
croyances, nombre de replans, messages reçus/envoyés, valeur Q des actions principales,
taux d'abandon d'intentions impossibles.

Macro : buts, tirs, occasions, passes tentées/réussies, progression moyenne du ballon,
pertes de balle, temps de récupération, possession, dispersion spatiale, récompense
cumulée, variance entre épisodes.

Collecte : `mesa.DataCollector` avec `model_reporters` et `agent_reporters`.

---

## 11. Scénarios expérimentaux guidés

**Scénario A — Pression sur le porteur.** Défenseur à moins de 2 m ; vérifier
`pressure=HIGH`, désir `KEEP_POSSESSION`, comparer décision à règles et décision apprise.

**Scénario B — Information contradictoire.** Perception : A3 libre ; message ancien :
A3 marqué. Expliquer l'information retenue ; inverser la confiance des sources et rejouer.

**Scénario C — Plan devenu impossible.** Plan A1 → passe A2 → A2 tire ; un adversaire
ferme la ligne avant la passe ; A1 abandonne le plan mais peut conserver l'intention
`CREATE_SHOT` ; nouveau plan avec A3.

**Scénario D — Mauvais raccourci.** Récompenser fortement toute passe réussie sans
récompenser la progression ; entraîner ; observer les passes latérales ; corriger la
récompense ; comparer.

---

## 12. Questions de synthèse pour le rapport

1. Architecture interne retenue et pourquoi ?
2. Différence entre automate et architecture BDI ?
3. Croyances perçues vs déduites vs reçues par message ?
4. Gestion d'une contradiction entre deux croyances ?
5. Quels désirs peuvent être simultanément candidats ?
6. Quand une intention est-elle maintenue / satisfaite / abandonnée ?
7. Une action de football avec préconditions et postconditions ?
8. Exemple de plan en boucle ouverte devenu inadéquat ?
9. Comment la communication modifie-t-elle plan ou intention ?
10. Définition de l'état pour le Q-learning et informations perdues à la discrétisation ?
11. La fonction de récompense peut-elle provoquer un comportement indésirable ?
12. Quels comportements collectifs émergent sans règle centrale ?
13. Quelle configuration est la plus robuste aux changements ? Justifier par les mesures.

---

## 13. Livrables finaux

1. Code source complet avec séparation claire des modules.
2. Diagramme d'architecture du joueur final.
3. Rapport de **8 à 12 pages** (choix, expériences, résultats).
4. Tableau comparatif RÉACTIF / BDI / BDI+PLAN / HYBRIDE.
5. Traces d'exécution : révision de croyance, changement d'intention, replan, mise à jour Q.
6. Démonstration d'un scénario imposé par l'enseignant.

---

## 14. Grille d'évaluation (20 pts)

| Critère | Indicateurs | Pts |
|---|---|---|
| Architecture d'agent | modules séparés, arbitrage réactif/délibératif explicite | 3 |
| Croyances et révision | croyances typées, sources, traitement d'une contradiction | 3 |
| BDI | désirs, délibération, engagement, abandon/satisfaction | 3 |
| Planification | pré/postconditions, plan valide, replanification | 3 |
| Communication / coordination | messages influençant croyances, intentions, plans | 2 |
| Apprentissage | état/action/récompense cohérents, exploration, mise à jour Q | 3 |
| Expérimentation | comparaison reproductible, indicateurs micro/macro | 2 |
| Qualité code / rapport | lisibilité, justification, limites, démonstration | 1 |
| **Total** | | **20** |

---

## 15. Annexes

**Annexe A — squelette d'intégration.** `PlayerAgent.__init__` contient `beliefs`,
`desires`, `intention`, `current_plan`, `inbox`, `last_action`, `last_reward`,
`learner = QLearner([PASS, DRIBBLE, SHOOT])`. `step()` enchaîne : observer → réviser →
messages → couche réactive → BDI → planification → candidats → choix → état avant →
exécution → état après → récompense → mise à jour Q.

**Annexe B — journal d'explicabilité.** `explain_decision(action)` retourne :
`tick`, `beliefs`, `desires`, `intention`, `plan`, `chosen_action`, `q_value`, `reason`.

Exemple attendu : « Le joueur A4 croit que la pression est forte et qu'A7 est libre.
Son désir prioritaire est de conserver la possession. Il maintient l'intention PROGRESS,
abandonne le plan de dribble car une précondition n'est plus satisfaite, replannifie une
passe vers A7 et choisit PASS. »

**Idée finale :** le résultat n'est pas seulement « un jeu qui fonctionne », mais un
véritable SMA dont les mécanismes de décision sont observables, explicables,
expérimentés, comparés et évalués.
