# Football multi-agent — TP0 → TP6

**Auteur : Sesena** — [github.com/sesena0u0](https://github.com/sesena0u0)

Prototype de football multi-agent en **Python / Mesa**, construit incrémentalement
conformément au sujet de Master 2 Systèmes Multi-Agents (ESMIA Innovation) :

| Étape | Capacité | Implémentation |
|---|---|---|
| TP0 | agent réactif | `behaviours.py` : automate CHASE / ATTACK / SUPPORT / DEFEND |
| TP1 | architecture explicite | `behaviours.py` + `tactics.py` : subsomption, règles de production, évaluation tactique |
| TP2 | BDI | `beliefs.py` + `agents.py` : croyances, révision, désirs, intentions |
| TP3 | planification | `planning.py` : préconditions/effets, BFS, replan, plans multi-agents |
| TP4 | communication | `messages.py` : INFORM / REQUEST / PROPOSE / CONFIRM |
| TP5 | apprentissage | `learning.py` : Q-learning tabulaire, ε-glouton, état enrichi |
| TP6 | hybride | `agents.py` : arbitrage réactif > BDI > plan > communication > Q |

Le sujet synthétisé est dans [`docs/SUJET.md`](docs/SUJET.md), le suivi du projet
dans [`docs/PLAN.md`](docs/PLAN.md), l'architecture dans
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), le rapport dans
[`docs/RAPPORT.md`](docs/RAPPORT.md) et des traces commentées dans
[`docs/TRACE_EXAMPLE.md`](docs/TRACE_EXAMPLE.md).

## Installation

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Testé avec Python 3.11, Mesa 3.3.1, pygame 2.6.1, numpy, matplotlib.

## Jeu complet (menu)

```bash
python main.py          # nouveau jeu : accueil, équipes, composition, match
python main.py --test   # ancien viewer + match immédiat
```

Le nouveau jeu utilise `teams/` (10 clubs fictifs, 15 joueurs chacun) et ne
dépend pas de `config/`. Le mode `--test` conserve les configurations et le
viewer d'origine.

- choix de l’équipe et de l’adversaire ;
- format de 5v5 à 11v11 ;
- durée de mi-temps, vitesse de simulation, caméra ;
- composition avec drag & drop, déplacement des positions sur le terrain,
  bouton **SWITCH** pour échanger deux joueurs ;
- changements préparés en match puis appliqués au prochain but ou à la mi-temps ;
- horloge de match `00:00 → 45:00 → 90:00` (plus de ticks affichés) ;
- coup d’envoi manuel avec `ESPACE` / clic ;
- filet déformable, célébration du buteur vers le coin, coéquipiers proches ;
- changement de côté à la mi-temps ;
- sons Pixabay pour le public, les buts et les coups de sifflet, sons d’UI générés localement ;
- volume du tacle réduit de moitié.

Crédits : **Sesena** — [github.com/sesena0u0](https://github.com/sesena0u0).

## Démonstration live (ancien viewer)

```bash
python main.py --mode hybrid
```

Contrôles : `ESPACE` pause, `N` pas à pas, `R` reset, `I` infos, `C` caméra
(terrain complet / suivi du ballon), `+`/`-` zoom, `ÉCHAP` quitter.

### Habillage pixel art

Les joueurs, le gardien et le ballon utilisent le pack
[Retro Football Kit](https://leckie1989.itch.io/kit-retro-football) de
**Leckie Pixel Studio** (`assets/apixelkit/`, échantillon gratuit).

- maillot bleu d'origine, maillot rouge obtenu par échange de palette ;
- gardien jaune (Red) ou bleu (Blue) ;
- animations `idle`, `run`, `kick`, `tacle`, `célébration`, plongeon et arrêt ;
- ballon animé selon la distance parcourue.

Le **terrain reste dessiné par le code** (`viewer.py`), pas par des tuiles.
Si le pack est absent, le viewer revient automatiquement aux cercles vectoriels.

Autres configurations :

```bash
python main.py --mode reactive
python main.py --mode bdi
python main.py --mode bdi_plan
python main.py --mode hybrid --seed 7 --trace
python main.py --mode hybrid --learn --epsilon 0.2

# Joueurs, postes, positions et vitesses personnalisés
python main.py --config config/default_5v5.json   # lent par défaut
python main.py --config config/rapide_5v5.json
python main.py --config config/3v3.json
python main.py --config config/11v11_grand.json   # grand terrain 11v11
```

La configuration JSON est décrite dans [`config/README.md`](config/README.md) :
nombre de joueurs, rôle, position, vitesse individuelle, vitesses de passe/tir,
taille du terrain.

Options utiles :

| Option | Effet |
|---|---|
| `--seed N` | reproductibilité |
| `--max-ticks N` | durée d'un match |
| `--ticks-per-frame N` | accélérer la simulation |
| `--learn` | apprendre pendant la démo (hybride) |
| `--trace` | écrire `results/trace_<mode>_<seed>.jsonl` |

## Tests

```bash
python -m pytest -q
```

137 tests couvrent le modèle, l'automate, les croyances, le BDI, la planification,
les messages, le Q-learning, l'arbitrage réactif, l'évaluation tactique (xG/passes/
duels), la discipline de poste, le chargement JSON, le gardien, les sprites pixel
art et un smoke test des expériences.

## Expériences (4 configurations, mêmes graines)

```bash
python -m football_sma.experiments --episodes 30 --train-episodes 20 --max-ticks 600

# Réévaluer avec une table Q déjà entraînée (sans refaire l'entraînement)
python -m football_sma.experiments --episodes 30 --train-episodes 0 --q results/q_hybrid.json
```

Cela produit dans `results/` :

- `summary.csv` : un épisode par ligne ;
- `aggregate.csv` : moyenne ± écart-type par configuration ;
- `q_hybrid.json` : table Q apprise ;
- `training_curve.csv` / `training_curve.png` : entraînement hybride ;
- `comparison.png` : comparaison des configurations ;
- `RESULTATS.md` : tableau prêt à intégrer au rapport.

Protocole : les quatre configurations utilisent **les mêmes graines d'évaluation**.
HYBRIDE est entraîné sur des graines séparées, puis évalué avec `learning=False`
et `epsilon=0`.

> Le run complet (30 épisodes × 4 configs + 20 épisodes d'entraînement, 600 ticks)
> prend environ 20 minutes sur une machine standard à cause de l'évaluation
> tactique. Pour un test rapide :
> `python -m football_sma.experiments --episodes 3 --train-episodes 5 --max-ticks 300`.

## Scénarios guidés A → D

```bash
python -m football_sma.scenarios
```

- **A** : pression sur le porteur (règle vs couche réactive vs Q) ;
- **B** : information contradictoire (perception vs message ancien) ;
- **C** : plan devenu impossible (INFORM → invalidation → replan) ;
- **D** : mauvais raccourci de récompense (passes sans progression).

Le rapport est écrit dans `results/SCENARIOS.md`.

## Structure

```
football_sma/
  config.py        paramètres, modes, récompenses, formation
  model.py         SoccerModel : terrain, possession, buts, score, métriques
  ball.py          ballon (porteur, vol, capture)
  agents.py        PlayerAgent : orchestrateur et actions
  attributes.py    attributs 0–100 (physique, technique, mental, gardien)
  behaviours.py    FSM TP0, subsomption TP1, règles de production
  movement.py       accélération, décélération, rotation limitée
  duels.py          contacts, poussées, ballon libre
  kick.py          impulsion de passe/tir selon la force et la technique
  goalkeeper.py    états READY / DIVE / GET_UP / HOLD du gardien
  tactics.py       xG, lignes de passe, dribble, pressing, marquage
  ball.py          ballon (masse, friction, rebond, vol, capture)
  beliefs.py       croyances et révision
  planning.py      actions symboliques, BFS, plans multi-agents, conflits
  messages.py      messages et bus différé
  learning.py      Q-learning
  metrics.py       agrégation et exports
  experiments.py   protocole 4 configs × seeds
  scenarios.py     scénarios A → D
  viewer.py        rendu pygame (séparé du modèle)
  main.py          CLI
main.py            lanceur racine
tests/             tests par TP
config/            configurations JSON (joueurs, postes, vitesses)
docs/              sujet, plan, architecture, rapport
results/           sorties générées
```

## Notes de conception

- Le terrain est un `ContinuousSpace` Mesa 800 × 500 ; deux équipes de 5
  (`GK, DEF, DEF, MID, FWD`).
- Le ballon est **attaché au porteur** ; il ne vole que pendant une passe ou un tir.
- La simulation est **déterministe** à graine fixée (`random.Random` interne).
- Le modèle n'importe jamais pygame : les expériences tournent en headless.
- La **physique du déplacement** est inertielle : accélération, décélération,
  rotation limitée ; un joueur ne peut pas inverser sa course instantanément.
- Le **ballon n'est pas collé** : le porteur le pousse par touches, un virage
  serré ou une course trop rapide peut le faire échapper, et la réception dépend
  de `first_touch`.
- Une couche `tactics.py` évalue avant d'agir : xG approximatif, angle et défenseurs
  dans le cône de tir, lignes de passe, ouverture du receveur, espace de dribble.
  Les passes dont la ligne est coupée sont rejetées.
- **Discipline de poste** : un ou deux joueurs seulement chassent/pressent le
  ballon ; les autres tiennent leur zone. Un défenseur peut monter quand l'équipe
  attaque (limite à ~46 % du terrain) mais redescend en défense ; un attaquant
  reste haut au lieu de s'enterrer dans sa surface.
- Les placements collectifs gèrent pressing, marquage côté but et soutien par rôle.
- Les duels sont possibles : un adversaire proche peut tacler et prendre le ballon.
- La trace d'explicabilité contient tick, croyances, désirs, intention, plan,
  action, module déclencheur, valeur Q et raison.
- Le Q-learning ne s'applique qu'au **porteur** (`PASS`, `DRIBBLE`, `SHOOT`), comme
  demandé par le sujet ; son état inclut pression, ouverture de passe, qualité de
  tir et nombre de défenseurs proches.
- Un plan `SHOOT` est rejeté si la décision tactique (`should_shoot`) le juge
  mauvais : les tirs de loin ne sont plus exécutés par la planification seule.
- Le gardien peut sortir en 1-contre-1 et ne peut utiliser les mains que dans sa
  surface.
# footy
