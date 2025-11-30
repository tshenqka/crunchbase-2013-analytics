import pandas as pd
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.session import ServerSession
from pathlib import Path

## Initialize MCP server

mcp = FastMCP(
    "VC Analysis Server",
    json_response=True
)

## Load and clean data

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data"

companies = pd.read_csv(DATA_PATH / "crunchbase-companies.csv", encoding="latin1")
rounds = pd.read_csv(DATA_PATH / "crunchbase-rounds.csv", encoding="latin1")
investments = pd.read_csv(DATA_PATH / "crunchbase-investments.csv", encoding="latin1")
acquisitions = pd.read_csv(DATA_PATH / "crunchbase-acquisitions.csv", encoding="latin1")

companies = companies.drop(columns=[c for c in ['last_milestone_at'] if c in companies.columns])
investments = investments.drop(columns=[c for c in ['investor_category_code', 'investor_state_code'] if c in investments.columns])
acquisitions = acquisitions.drop(columns=[c for c in ['price_amount', 'acquirer_state_code'] if c in acquisitions.columns])

## Tools

import re

@mcp.tool(title="Funding History for a Company")
def get_funding_history(company_name: str) -> dict:
    """
    Return funding rounds for companies whose name matches the query,
    preferring exact matches and falling back to word-boundary matches.
    """

    query = company_name.strip()

    # 1) Try exact, case-insensitive name match
    exact = rounds[
        rounds["company_name"].str.casefold() == query.casefold()
    ]

    if not exact.empty:
        df = exact.copy()
        df = df.sort_values("funded_year")
        results = df[[
            "company_name",
            "funded_year",
            "funding_round_type",
            "raised_amount_usd",
        ]].to_dict(orient="records")

        return {
            "query": company_name,
            "match_type": "exact_name",
            "rounds": results,
        }

    pattern = r"\b" + re.escape(query) + r"\b"

    word_match = rounds[
        rounds["company_name"].str.contains(pattern, case=False, regex=True, na=False)
    ]

    if word_match.empty:
        return {
            "query": company_name,
            "match_type": "none",
            "rounds": [],
            "note": "No companies found matching that name.",
        }

    df = word_match.copy().sort_values("funded_year")

    results = df[[
        "company_name",
        "funded_year",
        "funding_round_type",
        "raised_amount_usd",
    ]].to_dict(orient="records")

    return {
        "query": company_name,
        "match_type": "word_boundary",
        "rounds": results,
    }

@mcp.tool(title="Top Investors by Deal Activity")
def top_investors_by_activity(n: int = 20) -> dict:
    """Return the top N most active investors by deal count."""
    df = (
        investments.groupby("investor_name")
        .agg(
            deals=("company_name", "count"),
            unique_portfolio=("company_name", "nunique")
        )
        .sort_values("deals", ascending=False)
        .head(n)
    )

    return {"top_investors": df.reset_index().to_dict(orient="records")}

@mcp.tool(title="Investor Sector Exposure")
def investor_sector_exposure(investor_name: str, top_n: int = 10) -> dict:
    """
    For a given investor, show which sectors (category_code) they are most
    exposed to, based on the total funding of companies they invested in.

    Dollars are approximated as the company's total funding (funding_total_usd),
    credited fully to each investor who participated.
    """

    if "investor_name" not in investments.columns or "company_name" not in investments.columns:
        return {
            "query": investor_name,
            "error": "investments table must have investor_name and company_name."
        }

    # Figure out which column in `companies` holds the name
    comp_name_col = "company_name" if "company_name" in companies.columns else None
    if comp_name_col is None and "name" in companies.columns:
        comp_name_col = "name"

    if comp_name_col is None:
        return {
            "query": investor_name,
            "error": "companies table has no recognizable company name column."
        }

    # Filter investments for this investor (exact, case-insensitive)
    query = investor_name.strip()
    inv_sub = investments[
        investments["investor_name"].astype(str).str.casefold() == query.casefold()
    ]

    if inv_sub.empty:
        return {
            "query": investor_name,
            "sectors": [],
            "note": "No investments found for this investor."
        }

    # Unique portfolio companies
    portfolio = inv_sub[["company_name"]].dropna().drop_duplicates()

    # Attach sector + total funding from companies
    cols = [comp_name_col]
    if "category_code" in companies.columns:
        cols.append("category_code")
    if "funding_total_usd" in companies.columns:
        cols.append("funding_total_usd")

    comp_meta = companies[cols].drop_duplicates()
    comp_meta = comp_meta.rename(columns={comp_name_col: "company_name"})

    merged = portfolio.merge(comp_meta, on="company_name", how="left")

    if "category_code" not in merged.columns:
        return {
            "query": investor_name,
            "error": "companies table must have category_code to compute sectors."
        }

    # Use company total funding, fallback to 0 if missing
    if "funding_total_usd" in merged.columns:
        # 🔧 KEY FIX: ensure numeric funding values
        merged["funding_total_usd"] = pd.to_numeric(
            merged["funding_total_usd"], errors="coerce"
        ).fillna(0.0)

        group = (
            merged.groupby("category_code", dropna=True)
            .agg(
                total_funding_usd=("funding_total_usd", "sum"),
                num_companies=("company_name", "nunique"),
            )
            .reset_index()
        )
        group = group[group["total_funding_usd"] > 0]
        sort_cols = ["total_funding_usd", "num_companies"]
    else:
        # If no funding_total_usd, fall back to counting companies
        group = (
            merged.groupby("category_code", dropna=True)
            .agg(num_companies=("company_name", "nunique"))
            .reset_index()
        )
        sort_cols = ["num_companies"]

    if group.empty:
        return {
            "query": investor_name,
            "sectors": [],
            "note": "No sector information available for this investor's portfolio."
        }

    group = group.sort_values(sort_cols, ascending=False).head(top_n)

    sectors_out = []
    for _, row in group.iterrows():
        item = {
            "category_code": row["category_code"],
            "num_companies": int(row["num_companies"]),
        }
        if "total_funding_usd" in group.columns:
            item["total_funding_usd"] = float(row["total_funding_usd"])
        sectors_out.append(item)

    return {
        "query": investor_name,
        "sectors": sectors_out,
    }

@mcp.tool(title="Top Investors in Sector")
def sector_top_investors(category_code: str, top_n: int = 10) -> dict:
    """
    For a given sector (category_code), return the investors that are most active:
    - how many companies in this sector they've backed
    - how many total deals in this sector
    """

    if "category_code" not in companies.columns:
        return {
            "query": category_code,
            "error": "companies table must have category_code."
        }

    # Figure out which column in `companies` holds the name
    comp_name_col = "company_name" if "company_name" in companies.columns else None
    if comp_name_col is None and "name" in companies.columns:
        comp_name_col = "name"

    if comp_name_col is None:
        return {
            "query": category_code,
            "error": "companies table has no recognizable company name column "
                     "(expected 'company_name' or 'name')."
        }

    if not {"company_name", "investor_name"}.issubset(investments.columns):
        return {
            "query": category_code,
            "error": "investments table must have company_name and investor_name."
        }

    # Companies in this sector (case-insensitive match)
    sector = category_code.strip().lower()

    cols = [comp_name_col]
    if "funding_total_usd" in companies.columns:
        cols.append("funding_total_usd")

    sector_companies = (
        companies[
            companies["category_code"].astype(str).str.lower() == sector
        ][cols]
        .drop_duplicates()
        .rename(columns={comp_name_col: "company_name"})
    )

    if sector_companies.empty:
        return {
            "query": category_code,
            "investors": [],
            "note": "No companies found in this sector."
        }

    # Investments into companies in this sector
    inv_sub = investments.merge(
        sector_companies[["company_name"]],
        on="company_name",
        how="inner",
    )

    if inv_sub.empty:
        return {
            "query": category_code,
            "investors": [],
            "note": "No investors found for this sector."
        }

    # Attach funding_total_usd so we can approximate portfolio funding
    inv_sub = inv_sub.merge(
        sector_companies,
        on="company_name",
        how="left",
    )

    # Ensure numeric funding values; your column is object
    if "funding_total_usd" in inv_sub.columns:
        inv_sub["funding_total_usd"] = pd.to_numeric(
            inv_sub["funding_total_usd"], errors="coerce"
        ).fillna(0.0)
    else:
        inv_sub["funding_total_usd"] = 0.0

    grouped = (
        inv_sub.groupby("investor_name")
        .agg(
            num_companies=("company_name", "nunique"),
            deals=("company_name", "count"),
            total_portfolio_funding_usd=("funding_total_usd", "sum"),
        )
        .reset_index()
        .sort_values(["num_companies", "deals"], ascending=False)
        .head(top_n)
    )

    investors_out = []
    for _, row in grouped.iterrows():
        investors_out.append({
            "investor_name": row["investor_name"],
            "num_companies": int(row["num_companies"]),
            "deals": int(row["deals"]),
            "total_portfolio_funding_usd": float(row["total_portfolio_funding_usd"]),
        })

    return {
        "query": category_code,
        "investors": investors_out,
    }

@mcp.tool(title="Investor Success Stats")
def investor_success_stats(investor_name: str, min_rounds: int = 3) -> dict:
    """
    For a given investor, compute how 'successful' their portfolio is.

    A portfolio company is considered successful if:
      - it has raised at least `min_rounds` funding rounds, OR
      - it appears in the acquisitions table (i.e., had an exit).

    Returns overall success rate and a breakdown of successful vs unsuccessful
    portfolio companies.
    """

    if not {"investor_name", "company_name"}.issubset(investments.columns):
        return {
            "query": investor_name,
            "error": "investments table must have investor_name and company_name."
        }

    if "company_name" not in rounds.columns:
        return {
            "query": investor_name,
            "error": "rounds table must have company_name."
        }

    # Determine how acquisitions refer to the acquired company
    acq_company_col = None
    for cand in ["company_name", "acquired_company_name"]:
        if cand in acquisitions.columns:
            acq_company_col = cand
            break

    # Filter investments for this investor
    query = investor_name.strip()
    inv_sub = investments[
        investments["investor_name"].astype(str).str.casefold() == query.casefold()
    ]

    if inv_sub.empty:
        return {
            "query": investor_name,
            "portfolio_size": 0,
            "success_rate": 0.0,
            "successful_companies": [],
            "unsuccessful_companies": [],
            "note": "No portfolio companies found for this investor."
        }

    portfolio = inv_sub[["company_name"]].dropna().drop_duplicates()

    # Precompute rounds count per company
    rounds_counts = (
        rounds.groupby("company_name")
        .size()
        .reset_index(name="num_rounds")
    )

    portfolio = portfolio.merge(rounds_counts, on="company_name", how="left")
    portfolio["num_rounds"] = portfolio["num_rounds"].fillna(0).astype(int)

    # Precompute exits
    if acq_company_col is not None:
        exits = acquisitions[[acq_company_col]].dropna().drop_duplicates()
        exits = exits.rename(columns={acq_company_col: "company_name"})
        exits["had_exit"] = True
        portfolio = portfolio.merge(exits, on="company_name", how="left")
        portfolio["had_exit"] = portfolio["had_exit"].fillna(False)
    else:
        portfolio["had_exit"] = False

    # Success rule
    portfolio["is_success"] = (portfolio["num_rounds"] >= int(min_rounds)) | portfolio["had_exit"]

    total = len(portfolio)
    num_success = int(portfolio["is_success"].sum())
    success_rate = float(num_success / total) if total > 0 else 0.0

    # Build small lists of companies (not the whole thing if huge)
    successful_companies = []
    unsuccessful_companies = []

    for _, row in portfolio.iterrows():
        record = {
            "company_name": row["company_name"],
            "num_rounds": int(row["num_rounds"]),
            "had_exit": bool(row["had_exit"]),
        }
        if row["is_success"]:
            successful_companies.append(record)
        else:
            unsuccessful_companies.append(record)

    return {
        "query": investor_name,
        "portfolio_size": total,
        "min_rounds_for_success": int(min_rounds),
        "num_successful": num_success,
        "num_unsuccessful": int(total - num_success),
        "success_rate": success_rate,
        "successful_companies": successful_companies,
        "unsuccessful_companies": unsuccessful_companies,
    }

@mcp.tool(title="Sector Round Progression")
def sector_round_progression(category_code: str) -> dict:
    """
    For a given sector (category_code), estimate how easy it is for companies
    to raise successive rounds:

      - P(Series A | seed/angel)
      - P(Series B | Series A)
      - P(Series C+ | Series B)

    Uses companies in this sector that have at least one funding round.
    """

    if "category_code" not in companies.columns:
        return {
            "query": category_code,
            "error": "companies table must have category_code."
        }

    # Figure out which column in `companies` holds the name
    comp_name_col = "company_name" if "company_name" in companies.columns else None
    if comp_name_col is None and "name" in companies.columns:
        comp_name_col = "name"

    if comp_name_col is None:
        return {
            "query": category_code,
            "error": "companies table has no recognizable company name column "
                     "(expected 'company_name' or 'name')."
        }

    if not {"company_name", "funding_round_type"}.issubset(rounds.columns):
        return {
            "query": category_code,
            "error": "rounds table must have company_name and funding_round_type."
        }

    # Companies in this sector
    sector = category_code.strip().lower()
    sector_companies = (
        companies[
            companies["category_code"].astype(str).str.lower() == sector
        ][[comp_name_col]]
        .drop_duplicates()
        .rename(columns={comp_name_col: "company_name"})
    )

    if sector_companies.empty:
        return {
            "query": category_code,
            "transitions": [],
            "note": "No companies found in this sector."
        }

    # Rounds for companies in this sector
    r = rounds.merge(sector_companies, on="company_name", how="inner")

    if r.empty:
        return {
            "query": category_code,
            "transitions": [],
            "note": "No funding rounds found for this sector."
        }

    # Normalize round types
    r["funding_round_type"] = r["funding_round_type"].astype(str).str.lower()

    def has_any_round(df, types):
        return df["funding_round_type"].isin(types).any()

    # Build per-company flags
    flags = []
    for company, sub in r.groupby("company_name"):
        # Your data has 'angel' but not 'seed' — keep 'seed' aliases for robustness.
        has_seed_angel = has_any_round(sub, {"seed", "seed-funding", "angel", "angel-funding"})
        has_series_a = has_any_round(sub, {"series-a", "series a"})
        has_series_b = has_any_round(sub, {"series-b", "series b"})
        # 🔧 KEY FIX: treat series-c+ as “series C or later”
        has_series_c = has_any_round(sub, {"series-c", "series c", "series-c+"})
        flags.append({
            "company_name": company,
            "has_seed_angel": has_seed_angel,
            "has_series_a": has_series_a,
            "has_series_b": has_series_b,
            "has_series_c": has_series_c,
        })

    fdf = pd.DataFrame(flags)

    # Helper to compute transitions
    def transition_stats(prev_col, next_col, label):
        denom = fdf[prev_col].sum()
        num = ((fdf[prev_col]) & (fdf[next_col])).sum() if denom > 0 else 0
        rate = float(num / denom) if denom > 0 else 0.0
        return {
            "transition": label,
            "from_companies": int(denom),
            "to_companies": int(num),
            "conversion_rate": rate,
        }

    transitions = [
        transition_stats("has_seed_angel", "has_series_a", "seed_or_angel_to_series_a"),
        transition_stats("has_series_a", "has_series_b", "series_a_to_series_b"),
        transition_stats("has_series_b", "has_series_c", "series_b_to_series_c_or_later"),
    ]

    return {
        "query": category_code,
        "num_companies_with_funding": int(len(fdf)),
        "transitions": transitions,
    }

@mcp.tool(title="Top Investors by Success")
def top_investors_by_success(
    min_rounds: int = 3,
    min_portfolio_size: int = 10,
    top_n: int = 20
) -> dict:
    """
    Compute the 'most successful' investors in the dataset.

    Success metric (per portfolio company):
      - A company is successful if it has >= `min_rounds` funding rounds
        OR it appears in the acquisitions table (had an exit).

    For each investor we compute:
      - portfolio_size: number of unique companies backed
      - num_successful: count of successful companies
      - success_rate: num_successful / portfolio_size

    We then filter to investors with at least `min_portfolio_size`
    companies and return the top N by success_rate (then portfolio size).
    """

    # Basic schema checks
    if not {"investor_name", "company_name"}.issubset(investments.columns):
        return {
            "error": "investments table must have investor_name and company_name."
        }

    if "company_name" not in rounds.columns:
        return {
            "error": "rounds table must have company_name."
        }

    # Figure out how acquisitions names the acquired company
    acq_company_col = None
    for cand in ["company_name", "acquired_company_name"]:
        if cand in acquisitions.columns:
            acq_company_col = cand
            break

    # 1) Start from unique (investor, company) pairs = portfolio positions
    portfolio = (
        investments[["investor_name", "company_name"]]
        .dropna()
        .drop_duplicates()
    )

    if portfolio.empty:
        return {
            "min_rounds_for_success": int(min_rounds),
            "min_portfolio_size": int(min_portfolio_size),
            "top_investors": [],
            "note": "No investor–company pairs found."
        }

    # 2) Attach number of rounds per company
    rounds_counts = (
        rounds.groupby("company_name")
        .size()
        .reset_index(name="num_rounds")
    )

    portfolio = portfolio.merge(
        rounds_counts,
        on="company_name",
        how="left"
    )
    portfolio["num_rounds"] = portfolio["num_rounds"].fillna(0).astype(int)

    # 3) Attach 'had_exit' flag per company
    if acq_company_col is not None:
        exits = (
            acquisitions[[acq_company_col]]
            .dropna()
            .drop_duplicates()
            .rename(columns={acq_company_col: "company_name"})
        )
        exits["had_exit"] = True

        portfolio = portfolio.merge(
            exits,
            on="company_name",
            how="left"
        )
        portfolio["had_exit"] = portfolio["had_exit"].fillna(False)
    else:
        portfolio["had_exit"] = False

    # 4) Success flag per (investor, company)
    portfolio["is_success"] = (
        (portfolio["num_rounds"] >= int(min_rounds)) | portfolio["had_exit"]
    )

    # 5) Aggregate per investor
    grouped = (
        portfolio.groupby("investor_name")
        .agg(
            portfolio_size=("company_name", "nunique"),
            num_successful=("is_success", "sum"),
        )
        .reset_index()
    )

    # Filter out very small portfolios (too noisy)
    grouped = grouped[grouped["portfolio_size"] >= int(min_portfolio_size)]

    if grouped.empty:
        return {
            "min_rounds_for_success": int(min_rounds),
            "min_portfolio_size": int(min_portfolio_size),
            "top_investors": [],
            "note": "No investors meet the minimum portfolio size threshold."
        }

    grouped["success_rate"] = (
        grouped["num_successful"] / grouped["portfolio_size"]
    )

    # Sort: highest success_rate first, then larger portfolios
    grouped = grouped.sort_values(
        ["success_rate", "portfolio_size"],
        ascending=[False, False]
    ).head(int(top_n))

    # Make JSON-friendly
    out = []
    for _, row in grouped.iterrows():
        out.append({
            "investor_name": row["investor_name"],
            "portfolio_size": int(row["portfolio_size"]),
            "num_successful": int(row["num_successful"]),
            "success_rate": float(row["success_rate"]),
        })

    return {
        "min_rounds_for_success": int(min_rounds),
        "min_portfolio_size": int(min_portfolio_size),
        "top_investors": out,
    }



# -----------------------------------------------------
# 6. Run the MCP Server
# -----------------------------------------------------
if __name__ == "__main__":
    mcp.run()