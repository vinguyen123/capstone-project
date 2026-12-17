# ACC Men's Basketball Analytics & Predictive Pipeline

## Team Members
* **Amilyn Estes**
* **Adeline Kwakye**
* **Maryam Ahmed**
* **Vi Nguyen**

---

## Data Sources & Pull Dates

1. **Bart Torvik Team Ratings CSV (`2027_team_results.csv`)**
   * **URL:** `https://barttorvik.com/2027_team_results.csv`
   * **Pull Dates (2026):** Nov 30, Dec 2, Dec 5, Dec 7, Dec 8, Dec 11, Dec 13

2. **ESPN Men's College Basketball Scoreboard & Summary APIs**
   * **Scoreboard URL:** `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=2&dates=20261114&limit=200`
   * **Summary URL:** `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401920307`
   * **Pull Dates (2026):** Nov 1 – Dec 13 (daily scoreboard pulls for completed games, with game summaries cached locally)

---

## How to Run the Notebook

1. **Clone the repository** and open the project folder:
   ```bash
   git clone https://github.com/vinguyen123/capstone-project.git
   cd capstone-project

2. **Install dependencies**: pip install pandas numpy requests pytz matplotlib seaborn fastapi uvicorn

   
---

## SQLite Database (`acc.db`)

| Table | Primary Key | Key Columns | Purpose |
| :--- | :--- | :--- | :--- |
| `teams` | `espn_id` | `espn_id`, `espn_name`, `torvik_name`, `is_acc` | Maps ESPN team IDs/names to Torvik names and flags ACC teams (`is_acc`). |
| `team_crosswalk` | `(source_name, source)` | `source_name`, `source`, `espn_id`, `torvik_name` | Reconciles team name variations across ESPN and Torvik (including 10 manual D1 mappings; non-D1 teams keep `torvik_name` as `NULL`). |
| `ratings` | `(torvik_name, snapshot_date)` | `torvik_name`, `snapshot_date`, `conf`, `record`, `adjoe`, `adjde`, `eff_margin`, `barthag`, `torvik_rank`, `barthag_rank`, `adjt`, `SOS`, `WAB` | Stores snapshot-dated Bart Torvik team ratings and efficiency margins. |
| `games` | `game_id` | `game_id`, `game_date`, `home_id`, `away_id`, `home_score`, `away_score`, `is_neutral`, `utc_timestamp` | Stores completed games with dates converted to `US/Eastern`. |
| `team_games` | `(game_id, team_id)` | `game_id`, `game_date`, `team_id`, `opponent_id`, `is_home`, `is_neutral`, `points_scored`, `points_allowed`, `margin`, `is_win`, `possessions` | Stores team-level rows (home and away per game) with box-score or fallback possession estimates. |
| `player_games` | `(game_id, player_id)` | `game_id`, `team_id`, `player_id`, `player_name`, `minutes`, `points`, `rebounds`, `assists`, `steals`, `blocks`, `turnovers` | Stores active player box-score stats per game. |

---
## API Address and Routes

## Live API and Routes

- **Live API:** (https://amilynestes1028.pythonanywhere.com)
- **API Documentation:** (https://amilynestes1028.pythonanywhere.com/docs)

### Available API Routes

All endpoints use the `GET` request method and return JSON data.

- `/teams` — Summary of all 18 ACC teams.
- `/teams/{team}` — Individual team summary and last five games.
- `/games?date=YYYY-MM-DD` — Games on a specified date.
- `/matchup?a=...&b=...` — Comparison of two teams.
- `/leaders?stat=points` — Player rankings by selected statistic.

The `/teams` endpoint is used in Section 6 of the capstone notebook to generate Chart 4 directly from the live API.
---
## Reflection Answers
1. For the 204 completed ESPN scoreboard games through December 13, 2026, our automated name-normalization process matched 155 of 166 unique ESPN teams directly to Bart Torvik's Division I ratings. The process started by standardizing team names through changing them to lowercase, replacing `&` with `and`, changing `State` to `St`, and removing punctuation. This left us with 11 teams that couldn't be matched automatically. Ten of the teams were Division I with slight differences in how their names were written (`Miami` → `Miami FL`, `American University` → `American`, `Texas A&M-Corpus Christi` → `Texas A&M Corpus Chris`, `Loyola Maryland` → `Loyola MD`, `Ole Miss` → `Mississippi`, `UConn` → `Connecticut`, `UAlbany` → `Albany`, `Bethune-Cookman` → `Bethune Cookman`, `Long Island University` → `LIU`, and `SE Louisiana` → `Southeastern Louisiana`). We handled these differences using a manual mapping dictionary. The only team that wasn't matched was `Adams State`, an NCAA Division II school, which was assigned `torvik_name = None`. This matching step was important for ACC teams. If a school such as `Miami` or `NC State` had remained unmatched (`torvik_name = NULL`), the inner joins between `teams` and `ratings` in Questions 1, 2, 4, and 6 would have excluded that school from our charts, ACC standings, and API responses without any obvious indication that data was missing.
  
2. In our pipeline, we calculated team possessions using detailed box-score statistics (FGA, TOV, FTA, OREB) from the cached ESPN game summaries whenever available, falling back to a score-based estimate only when summaries were missing. Alternatively, we could have used a static, simplified fallback formula across all games, such as `0.6 * (home_score + away_score) + 20.0` or a fixed pace constant of 70 possessions per game. Had we relied purely on the static fallback, our pace calculations (possessions) for individual games would have ignored the actual style of play (e.g., high-turnover/high-rebound slugfests versus clean, high-efficiency shooting games). This would have artificially flattened our pace estimates, leading to skewed ratings in Q4 where raw points per possession are measured. Teams that play at a very high pace but with low shooting efficiency would have had their efficiencies overstated, while slow, methodical teams would have had their defensive metrics distorted.
   
3.  The first thing we would see issues with would be with Bart Torvik's automated downloads and changes to ESPN's data. If the session cookies or request headers for Torvik's download are changed, it would return HTTP errors or bot checks. Any new team names or unexpected changes to the JSON field in the scoreboard would cause issues with our data collection. Our load_csv_text() would catch Torvik's download failures and check for HTML responses, empty files, and filename date-regex validation. Our checks in place raise a ValueError before an invalid file can be cached. For our ESPN and crosswalk issues, we'd rely on our assert len(matched_acc) == 18, uniqueness checks, comparing show_log() row counts between runs, and printing out unmatched teams. These checks would allow us to identify if a new opponent was incorrectly matched or if an ESPN endpoint stopped returning the expected records.
  
4. A clear point of divergence appears when comparing our raw efficiency metrics against Torvik's adjusted efficiencies in Q4. For example, in our raw calculation, Pittsburgh boasts a spectacular raw offensive efficiency of 73.51 because they scored highly against a relatively weak early-season schedule. However, Torvik's rating system adjusts for strength of schedule and opponent quality. Because Torvik penalizes offensive ratings when gained against poor defenses, Pittsburgh's adjusted offensive efficiency is lower than their raw offensive performance in our database. We believe Torvik's adjusted ratings because basketball analytics must control for external variables like opponent strength and venue. Raw statistics are highly dependent on scheduling, whereas adjusted ratings provide a truer reflection of team capability and predictive power.
   
5. Our team divided our project based on the pipeline, splitting between the ratings/crosswalk work and the ESPN scoreboard and box-score pulls. As well as splitting up the SQLite schema and queries, the API deployment, and our written analysis for the questions before coming together and answering our reflection questions together. We had clear communication and made each other aware whenever someone was working in the notebook to help us avoid any merge conflicts. One thing we would change with another week is pulling more data. Since we didn't start pulling our data until November 30th, compared to the earliest snapshot being November 18th, we do think we were slightly limited in the data that we had to work with. Having another week would give us more time to better analyze our data and see how our results vary with the additional information, helping our answers become a bit more accurate.

---
## Presentation Link
https://drive.google.com/file/d/19bHmv8gzzkMGX82unEpo3JWZY9CmrcOA/view?usp=sharing 
