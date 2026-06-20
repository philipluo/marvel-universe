# Marvel Universe Ontology Schema

This document describes the Neo4j graph schema for the Marvel Universe knowledge graph.
All queries in this agent are **read-only** (MATCH / OPTIONAL MATCH / RETURN only).

> **Note:** All data in this graph is in **Chinese** with English names as secondary fields.

## Node Labels

### Character
The central entity — heroes, villains, and supporting cast.

**Properties:**
- `name` (string, required) — Chinese display name (e.g. "蜘蛛侠", "钢铁侠")
- `name_en` (string) — English name (e.g. "Spider-Man", "Iron Man")
- `real_name` (string) — Secret identity / real name
- `species` (string) — Species/race (e.g. "人类", "阿斯加德人", "变种人")
- `abilities` (string) — Comma-separated list of abilities/powers
- `first_appearance` (string) — Comic or year of first appearance

**Data count:** 106 characters

**Example:**
```cypher
MATCH (c:Character {name: "蜘蛛侠"})
RETURN c.name, c.name_en, c.real_name, c.abilities
```

```cypher
-- Search by English name
MATCH (c:Character)
WHERE toLower(c.name_en) CONTAINS toLower("spider")
RETURN c.name, c.name_en
```

### Team
Groups and organizations of characters.

**Properties:**
- `name` (string, required) — Chinese team name (e.g. "复仇者联盟")
- `name_en` (string) — English team name (e.g. "Avengers")
- `type` (string) — Team type/category (e.g. "超级英雄团队", "情报机构")

**Data count:** 15 teams

**Example:**
```cypher
MATCH (t:Team {name: "复仇者联盟"})
RETURN t.name, t.name_en, t.type
```

### Item
Weapons, artifacts, and objects of significance.

**Properties:**
- `name` (string, required) — Item name (e.g. "振金盾牌", "无限手套")
- `type` (string) — Item category (e.g. "武器", "武器/防御", "宝石")

**Data count:** 29 items

**Example:**
```cypher
MATCH (i:Item)
WHERE i.type CONTAINS "武器"
RETURN i.name, i.type
```

### Location
Places within the Marvel Universe.

**Properties:**
- `name` (string, required) — Location name (e.g. "Asgard", "Wakanda", "New York City")
- `type` (string) — Location type (e.g. "维度", "城市", "国家")

**Data count:** 24 locations

**Example:**
```cypher
MATCH (l:Location {type: "城市"})
RETURN l.name
```

### Event
Major crossovers and story events.

**Properties:**
- `event_name` (string, required) — Event name in Chinese (e.g. "纽约之战")
- `year` (string) — Year the event takes place (e.g. "2012")

**Data count:** 17 events

**Example:**
```cypher
MATCH (e:Event)
WHERE e.year = "2012"
RETURN e.event_name, e.year
```

### Movie
Marvel Cinematic Universe films.

**Properties:**
- `title` (string, required) — Movie title in Chinese (e.g. "钢铁侠", "复仇者联盟")
- `year` (string) — Release year (e.g. "2008")

**Data count:** 27 movies

**Example:**
```cypher
MATCH (m:Movie)
WHERE m.year >= "2010"
RETURN m.title, m.year
ORDER BY m.year
```

## Relationship Types

All relationship types are in Chinese:

| Relationship (Chinese) | Meaning | From → To | Count |
|---|---|---|---|
| `成员` | Member of | Character → Team | 65 |
| `敌人` | Enemy of | Character → Character, Character → Team, Team → Character | 74 |
| `盟友` | Ally of | Character → Character, Character → Team, Team → Character | 34 |
| `使用` | Uses / Wields | Character → Item | 7 |
| `来自` | From / Originates | Character → Location | 7 |
| `亲属` | Relative of | Character → Character | 6 |
| `使者` | Ambassador / Emissary | Character → Character | 1 |

**Note:** `敌人` and `盟友` relationships can be between Character ↔ Character, Character → Team, or Team → Character. Always check both directions when querying.

## Example Cross-Entity Queries

**List team members (Chinese names):**
```cypher
MATCH (c:Character)-[:成员]->(t:Team)
WHERE t.name CONTAINS "复仇者"
RETURN c.name
```

**List team members (English name search):**
```cypher
MATCH (c:Character)-[:成员]->(t:Team)
WHERE toLower(t.name_en) CONTAINS toLower("avenger")
RETURN c.name, c.name_en
```

**Find enemies of a character:**
```cypher
MATCH (c:Character {name: "蜘蛛侠"})-[:敌人]->(enemy)
RETURN enemy.name
```

**Find allies of a character:**
```cypher
MATCH (c:Character {name: "美国队长"})-[:盟友]->(ally)
RETURN ally.name
```

**Characters and their items/weapons:**
```cypher
MATCH (c:Character)-[:使用]->(i:Item)
RETURN c.name, collect(i.name) AS items
```

**Character origin locations:**
```cypher
MATCH (c:Character)-[:来自]->(l:Location)
RETURN c.name, l.name
```

**Character relatives:**
```cypher
MATCH (c:Character {name: "洛基"})-[:亲属]->(rel:Character)
RETURN rel.name, rel.name_en
```

**Characters in a movie/event (via year matching):**
Movies and Events are separate labels. Cross-reference by year:
```cypher
MATCH (m:Movie {title: "复仇者联盟"})
RETURN m.title, m.year
```
Then manually search characters by event:
```cypher
MATCH (c:Character)
WHERE c.first_appearance CONTAINS "2012"
RETURN c.name, c.first_appearance
```

## General Search Patterns

**Search by Chinese name:**
```cypher
MATCH (c:Character)
WHERE c.name CONTAINS $search
RETURN c.name, c.name_en
LIMIT 20
```

**Search by English name (case-insensitive):**
```cypher
MATCH (c:Character)
WHERE toLower(c.name_en) CONTAINS toLower($search)
RETURN c.name, c.name_en
LIMIT 20
```

**Count entities by label:**
```cypher
MATCH (n:Character) RETURN count(n)  -- 106 characters
MATCH (n:Team) RETURN count(n)       -- 15 teams
MATCH (n:Item) RETURN count(n)       -- 29 items
MATCH (n:Location) RETURN count(n)   -- 24 locations
MATCH (n:Event) RETURN count(n)      -- 17 events
MATCH (n:Movie) RETURN count(n)      -- 27 movies
```
