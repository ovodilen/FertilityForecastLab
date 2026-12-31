from scripts.summarize_2026_births_vs_un import summarize_record


def test_calendar_ytd_annualizes_from_same_period_and_compares_with_un():
    row = {
        "iso3": "FRA",
        "period_type": "calendar_ytd",
        "actual_births": "532923",
        "prior_year_same_period_births": "539041",
        "prior_year_full_year_births": "643905",
        "un_wpp2024_medium_births_2026": "633972",
    }

    result = summarize_record(row)

    assert result["same_period_yoy_change_pct"] == "-1.135"
    assert result["annualized_2026_births"] == "636597"
    assert result["annualized_minus_un_wpp2024_births"] == "2625"
    assert result["annualized_minus_un_wpp2024_pct"] == "0.414"


def test_monthly_observation_is_not_annualized():
    row = {
        "iso3": "TWN",
        "period_type": "calendar_month",
        "actual_births": "7923",
        "prior_year_same_period_births": "",
        "prior_year_full_year_births": "",
        "un_wpp2024_medium_births_2026": "122589",
    }

    result = summarize_record(row)

    assert result["annualized_2026_births"] == ""
    assert result["annualized_minus_un_wpp2024_births"] == ""


def test_rolling_twelve_month_total_is_not_relabelled_calendar_year():
    row = {
        "iso3": "NZL",
        "period_type": "rolling_12m",
        "actual_births": "56325",
        "prior_year_same_period_births": "57393",
        "prior_year_full_year_births": "",
        "un_wpp2024_medium_births_2026": "",
    }

    result = summarize_record(row)

    assert result["same_period_yoy_change_pct"] == "-1.861"
    assert result["annualized_2026_births"] == ""
