# OOTP Manual Excerpts: Development, Potential and Scouting

Source: the official OOTP 24 online manual, [manuals.ootpdevelopments.com](https://manuals.ootpdevelopments.com/index.php?man=ootp24),
fetched 2026-12-12. Short quotes for reference when grounding the evaluation model; see the manual for the full text.
The companion summaries are `aging_and_development.md` and `ratings_and_attributes.md` in this folder.

## Potential ratings move

From *Player Development* (Important Game Concepts » The Player Model » Baseball Ratings):

> Players' current and potential ratings change over the course of a season or a career, according to OOTP's player
> development model.

> Very talented players often (but not always) develop more quickly. In addition, some players simply develop more
> quickly than others.

> All these factors can directly affect a player's current ratings or even his potential ratings.

> **Chance.** Chance also plays a hand in rating changes. Sometimes, the light bulb inside a player's head will just go
> on, and he will jump to a new level of play. Players can experience significant changes in their ratings and
> potential in a short time. Of course, the same is true in reverse. Some players will never live up to their potential.

Other factors listed on the same page: coaching, playing time (minor leaguers who barely play may develop more
slowly), age, challenge (a player dominating his level may not be developing quickly; an overmatched rookie can be
hurt), injuries (can lower current and potential ratings), spring training.

## Talent Change Randomness (TCR)

From *Game Options* (player development modifiers):

> This modifier controls how random player talent changes are. If the number is raised above 100, the possible amount
> of a talent change will have a larger minimum and maximum, leading to more significant changes in talent over the
> course of a player's career; if it's lowered below 100, the changes will be smaller and the player's general talent
> will remain unchanged. The effect will be most noticeable among the most skilled players.

## What a potential rating is

From *Ratings Overview*:

> A potential rating (such as Contact Potential) is your scouting director's assessment of how good this player could
> possibly become at this ability over time.

From *OVR and POT Ratings*: POT is based on the underlying potential ratings compared with the league average at that
position or role. For pitchers, OVR may use the current role while POT uses the projected future role.

## Scouting shapes the potential you see

From *Scouting Directors* (Projection attribute):

> A Scouting Director that favors ability will base players' potential ratings on what the player can already do and
> project what he thinks the player will become in the future. The director that favors tools will base the players'
> potential ratings on the maximum peak the player could achieve.

From *Scouting Players*: accuracy improves with the player's age and for players in your own organization.

> Scouts are much more likely to be inaccurate when determining potential for younger players.

## What this means for Stats++

- Scouted potential is an estimate that moves over time, not a cap. Breakouts can lift both current and potential
  ratings, and the effect is largest for the most skilled players.
- The scouting director's projection style changes what "potential" means from league to league and team to team
  (closer to a likely outcome when favoring ability, closer to a maximum when favoring tools). The StatsPlus API does
  not expose that setting.
- Potential for young players is the least accurate, so any rule that treats it as a ceiling should be checked against
  how potential actually changed in each league's rating history.
