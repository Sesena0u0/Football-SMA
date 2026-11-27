# Sound effects

Real ambience and impacts are from **Pixabay** under the
[Pixabay Content License](https://pixabay.com/service/license-summary/)
(free to use, no attribution required). They were trimmed, converted to mono
22.05 kHz WAV and faded for the game. The UI sounds and the tackle impact are
synthesised locally with numpy.

| File | Usage | Source |
|---|---|---|
| `ui_hover.wav` | menu hover | generated |
| `ui_click.wav` | menu click | generated |
| `kick.wav` | shot / clearance | [Soccer Ball Kick](https://pixabay.com/sound-effects/film-special-effects-soccer-ball-kick-37625/) — freesound_community |
| `pass.wav` | pass | [Soccer Kick](https://pixabay.com/sound-effects/film-special-effects-soccer-kick-6235/) — freesound_community |
| `tackle.wav` | tackle / duel | generated |
| `whistle_short.wav` | kick-off | [Referee Whistle](https://pixabay.com/sound-effects/film-special-effects-referee-whistle-568615/) — CharlesHeffley009 |
| `whistle_long.wav` | half time / full time | same whistle |
| `whistle_goal.wav` | goal whistle | same whistle |
| `goal.wav` | goal crowd | [Crowd Cheering](https://pixabay.com/sound-effects/people-crowd-cheering-379666/) — u_xg7ssi08yr |
| `celebration.wav` | long celebration | same crowd |
| `crowd_loop.wav` | stadium ambience (loop) | [football game in a big arena](https://pixabay.com/sound-effects/city-football-game-in-a-big-arena-31575/) — freesound_community |
| `halftime.wav` | half-time stinger | referee whistle |
| `fulltime.wav` | full-time stinger | referee whistle |

The Pixabay MCP available in this workspace exposes image/video search only,
not audio. The audio files were located on the public Pixabay sound pages and
downloaded as MP3, then converted locally with ffmpeg.
