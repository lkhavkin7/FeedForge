"""One-time generator for the 5 mock adapter fixture files (Section 9).
Not imported at runtime — its output (the committed *_sample.json files) is
what adapters actually read. Re-run manually if you want to regenerate.

Stores "hours_ago" rather than an absolute published_at; see
app/adapters/news/base.py for why (mock articles should never go stale).
"""
from __future__ import annotations

import json
import random
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent

# 10 (headline, detail) pairs per sector, shared across all 5 sources —
# each source wraps them in its own title/body phrasing below so the 5
# fixture files aren't byte-identical.
TOPICS: dict[str, list[tuple[str, str]]] = {
    "TECHNOLOGY": [
        ("Startup unveils new AI chip designed for edge devices", "The chip promises a significant boost in on-device inference speed while cutting power draw by nearly half."),
        ("Major cloud provider suffers hours-long outage", "Engineers traced the disruption to a misconfigured routing update that cascaded across multiple regions."),
        ("Open-source project reaches major version milestone", "Maintainers highlighted a new plugin architecture and long-requested performance improvements."),
        ("Researchers demonstrate breakthrough in quantum error correction", "The result reduces the number of physical qubits needed to sustain a single logical qubit."),
        ("Smartphone maker unveils foldable device refresh", "The updated hinge mechanism aims to address durability complaints from the previous generation."),
        ("Regulators open inquiry into app store practices", "The probe focuses on whether platform fees discourage competition from independent developers."),
        ("New programming language gains traction among backend teams", "Early adopters cite simpler concurrency primitives as the main draw."),
        ("Data center operator announces expansion plans", "The buildout is expected to add substantial compute capacity for AI workloads over the next two years."),
        ("Cybersecurity researchers disclose critical vulnerability", "A patch has already been released, and administrators are urged to update immediately."),
        ("Wearable device startup raises new funding round", "The company plans to use the capital to expand its health-tracking sensor lineup."),
    ],
    "BUSINESS": [
        ("Central bank holds interest rates steady", "Policymakers cited mixed signals on inflation as the reason for pausing further hikes."),
        ("Retail chain reports stronger than expected quarterly earnings", "Executives pointed to improved supply chain efficiency and steady consumer demand."),
        ("Two mid-size firms announce merger agreement", "The combined company expects to close the deal pending regulatory approval."),
        ("Startup completes early-stage funding round", "Investors cited the founding team's track record as a key factor in the decision."),
        ("Manufacturer announces new factory investment", "The facility is expected to create several hundred jobs once fully operational."),
        ("Airline reports rebound in travel demand", "Load factors returned to near pre-pandemic levels across most routes."),
        ("Commodity prices climb on supply concerns", "Analysts pointed to weather disruptions affecting key growing regions."),
        ("Major employer announces workforce restructuring", "The company said the changes are meant to streamline operations amid softer demand."),
        ("Housing market shows signs of cooling", "Mortgage rates remain a key factor weighing on buyer affordability."),
        ("Logistics firm expands delivery network", "The investment aims to cut average delivery times in underserved regions."),
    ],
    "SCIENCE": [
        ("Astronomers detect new exoplanet in habitable zone", "Follow-up observations will attempt to characterize the planet's atmosphere."),
        ("Researchers sequence genome of previously uncatalogued species", "The findings could help clarify the species' evolutionary relationships."),
        ("Study links sleep patterns to long-term memory formation", "Researchers say the results could inform future treatments for memory disorders."),
        ("New material shows promise for more efficient solar cells", "Lab tests recorded conversion efficiencies exceeding current commercial panels."),
        ("Marine biologists document unusual coral recovery", "The site had been considered a total loss following a previous bleaching event."),
        ("Physicists report progress on room-temperature superconductivity claim", "Independent labs are now attempting to replicate the results."),
        ("Climate researchers publish updated ice sheet projections", "The revised models incorporate newly available satellite data."),
        ("Paleontologists uncover new dinosaur fossil", "Initial analysis suggests the species was previously unknown to science."),
        ("Vaccine trial shows promising early results", "Researchers caution that larger trials are still needed before wider approval."),
        ("Space agency sets date for next launch window", "The mission will carry a suite of instruments for atmospheric research."),
    ],
    "POLITICS": [
        ("Lawmakers debate new budget proposal", "Negotiations are expected to continue ahead of the funding deadline."),
        ("Election officials report record early voter turnout", "Officials say expanded access measures appear to be driving the increase."),
        ("Government announces new infrastructure spending plan", "Officials say the funding will prioritize aging bridges and transit systems."),
        ("Diplomatic talks resume between neighboring countries", "Negotiators described the atmosphere as cautiously constructive."),
        ("Committee advances proposed regulatory reform", "The bill now heads to a full floor vote in the coming weeks."),
        ("Local officials respond to public records request controversy", "Transparency advocates say the delays raise accountability concerns."),
        ("New poll shows shifting public opinion on key issue", "Analysts caution the margin remains within the poll's stated error range."),
        ("Court issues ruling on contested redistricting map", "Both sides say they are reviewing the decision before deciding on an appeal."),
        ("Cabinet reshuffle announced amid policy review", "Observers say the changes signal a shift in near-term priorities."),
        ("City council approves contested zoning change", "Residents on both sides of the issue packed the public comment session."),
    ],
    "HEALTH": [
        ("Health officials issue updated guidance on seasonal illness", "The update reflects the latest surveillance data from regional clinics."),
        ("Study finds link between diet and long-term cardiovascular health", "Researchers followed participants over several years to reach the conclusion."),
        ("Hospital network expands access to telehealth services", "Officials say the expansion targets rural areas with limited specialist access."),
        ("Researchers report progress on new treatment for chronic condition", "The therapy is now moving into a larger phase of clinical testing."),
        ("Public health officials monitor localized outbreak", "Health workers are conducting contact tracing to limit further spread."),
        ("New guidelines released for pediatric screening", "Pediatricians say earlier detection could improve long-term outcomes."),
        ("Mental health advocates push for expanded insurance coverage", "Supporters say current coverage gaps leave many without affordable care."),
        ("Study examines effects of workplace stress on long-term health", "Researchers recommend employers consider structural changes rather than individual interventions."),
        ("Drug regulator approves new treatment option", "The approval follows a review of several late-stage clinical trials."),
        ("Researchers highlight gap in preventive care access", "The report points to cost as the leading barrier reported by patients."),
    ],
    "SPORTS": [
        ("Underdog team advances to championship round", "Coaches credited a disciplined defensive strategy for the upset."),
        ("Star athlete signs multi-year contract extension", "The deal keeps the player with the team through the next several seasons."),
        ("League announces rule change ahead of new season", "Officials say the change is meant to improve player safety."),
        ("Record-setting performance highlights weekend competition", "The previous record had stood for more than a decade."),
        ("Team announces new head coach hire", "The hire is expected to be formally introduced at a press conference this week."),
        ("Host city finalizes preparations for upcoming tournament", "Organizers say ticket demand has exceeded initial projections."),
        ("Veteran player announces retirement after long career", "Teammates and rivals alike praised the player's lasting impact on the sport."),
        ("Injury update raises questions ahead of key matchup", "The team's medical staff says a final decision will come closer to game day."),
        ("Underdog qualifier stuns higher-ranked opponent", "Analysts called the result one of the biggest upsets of the season."),
        ("Youth development program expands to new region", "Organizers hope the initiative will widen the sport's talent pipeline."),
    ],
    "WORLD_NEWS": [
        ("Regional leaders meet to discuss trade cooperation", "The talks come amid broader efforts to strengthen economic ties."),
        ("Aid organizations respond to natural disaster aftermath", "Relief workers say access to the hardest-hit areas remains difficult."),
        ("Ceasefire holds into second week amid ongoing talks", "Mediators say both sides have signaled cautious willingness to continue negotiations."),
        ("Global summit addresses cross-border climate initiatives", "Delegates are working toward a joint framework ahead of the summit's close."),
        ("Currency fluctuations raise concerns for import-reliant economies", "Central bankers in the region say they are monitoring the situation closely."),
        ("International observers monitor disputed election results", "Officials say a final certified count is expected within days."),
        ("Cross-border infrastructure project reaches key milestone", "The project is expected to improve regional trade connectivity once complete."),
        ("Humanitarian corridor opens after weeks of negotiation", "Aid groups say the corridor will allow critical supplies to reach affected communities."),
        ("Diplomatic delegation concludes multi-country tour", "Officials described the visit as focused on strengthening bilateral relationships."),
        ("Global health agency issues travel advisory update", "The update reflects the latest data from regional health ministries."),
    ],
}

SOURCES: dict[str, dict[str, str]] = {
    "newsapi": {
        "filename": "newsapi_sample.json",
        "body_suffix": " (Reporting via NewsAPI aggregated sources.)",
    },
    "guardian": {
        "filename": "guardian_sample.json",
        "body_suffix": " The Guardian understands further details are expected in the coming days.",
    },
    "nytimes": {
        "filename": "nytimes_sample.json",
        "body_suffix": " The New York Times reviewed documents related to the report.",
    },
    "gnews": {
        "filename": "gnews_sample.json",
        "body_suffix": " GNews aggregated coverage from multiple regional outlets.",
    },
    "mediastack": {
        "filename": "mediastack_sample.json",
        "body_suffix": " Mediastack sourced this summary from partner news feeds.",
    },
}


def generate() -> None:
    rng = random.Random(42)  # deterministic output — regenerating shouldn't churn the diff
    for source, meta in SOURCES.items():
        articles = []
        for sector, topics in TOPICS.items():
            for i, (headline, detail) in enumerate(topics):
                articles.append(
                    {
                        "title": headline,
                        "body": detail + meta["body_suffix"],
                        "sector": sector,
                        "external_id": f"{source}-{sector.lower()}-{i}",
                        "hours_ago": rng.randint(1, 20),
                    }
                )
        out_path = FIXTURES_DIR / meta["filename"]
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"articles": articles}, f, indent=2)
        print(f"wrote {out_path} ({len(articles)} articles)")


if __name__ == "__main__":
    generate()
