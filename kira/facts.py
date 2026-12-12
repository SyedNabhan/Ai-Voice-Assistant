"""Small, explicitly curated facts for common queries where guessing is costly.

Historical winners are taken from FIFA's official tournament history:
https://www.fifa.com/en/tournaments/mens/worldcup/articles/world-cup-champions-1982-2026-italy-argentina-germany-brazil-france-spain
"""

FIFA_MENS_WORLD_CUP_WINNERS = {
    1930: "Uruguay", 1934: "Italy", 1938: "Italy", 1950: "Uruguay",
    1954: "West Germany", 1958: "Brazil", 1962: "Brazil", 1966: "England",
    1970: "Brazil", 1974: "West Germany", 1978: "Argentina", 1982: "Italy",
    1986: "Argentina", 1990: "West Germany", 1994: "Brazil", 1998: "France",
    2002: "Brazil", 2006: "Italy", 2010: "Spain", 2014: "Germany",
    2018: "France", 2022: "Argentina",
}


def fifa_winner_answer(query: str) -> str | None:
    """Answer a clearly scoped historical men's FIFA World Cup winner query."""
    import re

    normalized = query.casefold()
    if not re.search(r"\bwho\b.*\bwon\b", normalized):
        return None
    if not re.search(r"\b(?:fifa|football|soccer)\b.*\bworld cup\b|\bfifa world cup\b", normalized):
        return None
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", normalized)
    if not year_match:
        return None
    winner = FIFA_MENS_WORLD_CUP_WINNERS.get(int(year_match.group(1)))
    if not winner:
        return None
    year = year_match.group(1)
    return f"{winner} won the {year} FIFA World Cup."
