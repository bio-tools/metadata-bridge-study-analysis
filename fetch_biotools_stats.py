"""Count the bio.tools entries added on or before a date, by repository provider.

Example: python fetch_biotools_stats.py 2026-12-17 --providers GitHub GitLab
"""

import argparse
from datetime import UTC, date, datetime
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

API = "https://bio.tools/api/tool/"
RESULTS = Path("results") / "biotools"

# Host patterns per provider. "gitlab.*" also covers self-hosted GitLab servers.
PROVIDERS = {
    "GitHub": ["github.com"],
    "GitLab": ["gitlab.*"],
    "Codeberg": ["codeberg.org"],
    "Bitbucket": ["bitbucket.org"],
}

# First path parts that are site pages, not repository owners.
NOT_OWNERS = {"about", "apps", "collections", "explore", "features", "marketplace", "orgs"}
NOT_OWNERS |= {"search", "settings", "sponsors", "topics", "users"}


def entry_urls(entry: dict) -> list[dict]:
    """The homepage and links of an entry, with the types of each link."""
    links = [
        {"field": "link", "types": link.get("type") or [], "url": link.get("url")}
        for link in entry.get("link") or []
    ]
    urls = [{"field": "homepage", "types": [], "url": entry.get("homepage")}, *links]
    return [item for item in urls if item["url"]]


def fetch_entries(until: date) -> list[dict]:
    """The ID, date added and URLs of every entry added on or before the date (UTC)."""
    session = requests.Session()
    retry = Retry(total=5, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retry))

    # Oldest first, so that fetching can stop at the first entry past the date.
    params = {"format": "json", "sort": "additionDate", "ord": "asc", "per_page": 100}
    page_number = 1
    entries = {}
    while True:
        response = session.get(API, params=params | {"page": page_number}, timeout=120)
        response.raise_for_status()
        page = response.json()
        for entry in page["list"]:
            added = entry["additionDate"]
            if date.fromisoformat(added[:10]) > until:
                return list(entries.values())
            if entry["biotoolsID"] in entries:
                raise RuntimeError("the registry changed while fetching, please run again")
            entries[entry["biotoolsID"]] = {
                "biotoolsID": entry["biotoolsID"],
                "added": added,
                "urls": entry_urls(entry),
            }
        print(f"\r{len(entries)} of at most {page['count']} entries", end="", flush=True)
        if not page["next"]:
            return list(entries.values())
        page_number += 1


def repository_provider(url: str) -> str | None:
    """The provider of a repository URL, or None if the URL is not a repository."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:  # malformed URL
        return None
    path = [part for part in parts.path.split("/") if part]
    if len(path) < 2 or path[0].lower() in NOT_OWNERS:
        return None
    for provider, patterns in PROVIDERS.items():
        if any(fnmatch(host, pattern) for pattern in patterns):
            return provider
    return None


def find_repositories(entries: list[dict]) -> pd.DataFrame:
    """One row per repository URL in a homepage or in a link of type Repository."""
    rows = [
        {
            "biotoolsID": entry["biotoolsID"],
            "added": entry["added"],
            "provider": provider,
            "field": item["field"],
            "url": item["url"],
        }
        for entry in entries
        for item in entry["urls"]
        if item["field"] == "homepage" or "Repository" in item["types"]
        if (provider := repository_provider(item["url"]))
    ]
    return pd.DataFrame(rows, columns=["biotoolsID", "added", "provider", "field", "url"])


def find_conflicts(repositories: pd.DataFrame) -> pd.DataFrame:
    """The entries with a repository link at another provider than their homepage."""
    homepages = repositories[repositories["field"] == "homepage"]
    links = repositories[repositories["field"] == "link"]
    pairs = homepages.merge(links, on=["biotoolsID", "added"], suffixes=("_homepage", "_link"))
    conflicts = pairs[pairs["provider_homepage"] != pairs["provider_link"]]
    columns = ["provider_homepage", "provider_link", "url_homepage", "url_link"]
    return conflicts[["biotoolsID", "added", *columns]].drop_duplicates()


def summarise(
    repositories: pd.DataFrame, conflicts: pd.DataFrame, providers: list[str], total: int
) -> pd.DataFrame:
    """The number of entries per provider, with conflicting entries counted only as conflicts."""
    clear = repositories[~repositories["biotoolsID"].isin(conflicts["biotoolsID"])]
    counts = clear.groupby("provider")["biotoolsID"].nunique()
    summary = counts.reindex(providers, fill_value=0).rename("entries").to_frame()

    # One row per pair of providers, whichever of the two is the homepage.
    sides = conflicts[["provider_homepage", "provider_link"]]
    pairs = sides.apply(lambda row: " and ".join(sorted(row, key=list(PROVIDERS).index)), axis=1)
    for pair, group in conflicts.groupby(pairs) if len(conflicts) else []:
        summary.loc[f"Conflict: {pair}"] = group["biotoolsID"].nunique()
    summary.loc["All conflicts"] = conflicts["biotoolsID"].nunique()

    summary.loc["Any of these"] = repositories["biotoolsID"].nunique()
    summary.loc["All bio.tools entries"] = total
    summary["percent"] = (100 * summary["entries"] / max(total, 1)).round(2)
    return summary.rename_axis("provider")


def biotools_stats(until: date, providers: list[str] | None = None) -> pd.DataFrame:
    """Fetch the entries up to a date, save the statistics and return the summary."""
    if until > datetime.now(UTC).date():
        raise ValueError("the date is in the future")
    providers = providers or list(PROVIDERS)
    entries = fetch_entries(until)
    print()
    repositories = find_repositories(entries)
    conflicts = find_conflicts(repositories)

    # Conflicts are found across all providers, then limited to the chosen ones.
    repositories = repositories[repositories["provider"].isin(providers)]
    conflicts = conflicts[conflicts["biotoolsID"].isin(repositories["biotoolsID"])]
    summary = summarise(repositories, conflicts, providers, len(entries))

    RESULTS.mkdir(parents=True, exist_ok=True)
    repositories.to_csv(RESULTS / f"{until}_repositories.csv", index=False)
    conflicts.to_csv(RESULTS / f"{until}_conflicts.csv", index=False)
    summary.to_csv(RESULTS / f"{until}_summary.csv")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Count bio.tools entries by repository provider.")
    parser.add_argument("date", type=date.fromisoformat, help="last date to include, YYYY-MM-DD")
    parser.add_argument("--providers", nargs="+", choices=PROVIDERS, default=list(PROVIDERS))
    args = parser.parse_args()

    try:
        summary = biotools_stats(args.date, args.providers)
    except ValueError as error:
        parser.error(str(error))
    print(f"bio.tools entries added up to {args.date}\n")
    print(summary.to_string())


if __name__ == "__main__":
    main()
