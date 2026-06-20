# Cypher Query Writing Skill

## Description

This skill provides knowledge about Neo4j Cypher query writing patterns, best practices, and syntax reference specifically for the Marvel Universe graph database.

## Usage

Use this skill when constructing or refining Cypher queries for the Marvel ontology.
**All relationship types in the database are in Chinese.**

## Marvel Relationship Types

| Type (Chinese) | Meaning | Direction |
|---|---|---|
| `成员` | MEMBER_OF | Character → Team |
| `敌人` | ENEMY_OF | Character ↔ Character or Team |
| `盟友` | ALLY_OF | Character ↔ Character or Team |
| `使用` | USES / WIELDS | Character → Item |
| `来自` | COMES_FROM | Character → Location |
| `亲属` | RELATIVE | Character → Character |
| `使者` | AMBASSADOR | Character → Character |

## Cypher Best Practices

### Pattern Matching (using Chinese relationship types)

**Basic node match (Chinese name):**
```cypher
MATCH (c:Character)
WHERE c.name CONTAINS "蜘蛛"
RETURN c.name
```

**Basic node match (English name, case-insensitive):**
```cypher
MATCH (c:Character)
WHERE toLower(c.name_en) CONTAINS toLower("spider")
RETURN c.name, c.name_en
```

**Team membership:**
```cypher
MATCH (hero:Character)-[:成员]->(team:Team)
WHERE toLower(team.name_en) CONTAINS toLower("avenger")
RETURN hero.name, team.name
```

**Enemies of a character:**
```cypher
MATCH (c:Character {name: "蜘蛛侠"})-[:敌人]->(enemy)
RETURN enemy.name
```

**Allies of a character:**
```cypher
MATCH (c:Character {name: "美国队长"})-[:盟友]->(ally)
RETURN ally.name
```

**Multi-hop paths:**
```cypher
MATCH (c:Character {name: "钢铁侠"})-[:盟友]->(ally:Character)-[:成员]->(t:Team)
RETURN ally.name AS ally_name, t.name AS team_name
```

### Filtering Patterns

**Case-insensitive search:**
```cypher
WHERE toLower(n.name_en) CONTAINS toLower("search_term")
```

**Filter by property:**
```cypher
MATCH (c:Character)
WHERE c.species CONTAINS "变种人"
RETURN c.name, c.abilities
```

### Aggregation

```cypher
MATCH (c:Character)-[:成员]->(t:Team)
RETURN t.name AS team, count(c) AS member_count
ORDER BY member_count DESC
```

```cypher
-- Character items/weapons
MATCH (c:Character)-[:使用]->(i:Item)
RETURN c.name, collect(i.name) AS items
```

### Optional Relationships

```cypher
MATCH (c:Character {name: "雷神托尔"})
OPTIONAL MATCH (c)-[:使用]->(i:Item)
RETURN c.name, collect(i.name) AS items
```

### Cross-entity Query

```cypher
-- Character with their team, origin, and items
MATCH (c:Character {name: "美国队长"})
OPTIONAL MATCH (c)-[:成员]->(t:Team)
OPTIONAL MATCH (c)-[:来自]->(l:Location)
OPTIONAL MATCH (c)-[:使用]->(i:Item)
RETURN c.name, c.name_en, t.name AS team, l.name AS origin, collect(DISTINCT i.name) AS items
```

## Neo4j Query Execution Rules

1. Always use parameterized queries — never concatenate user input into the Cypher string
2. All queries must be read-only (MATCH/OPTIONAL MATCH only)
3. Use LIMIT to bound result size (default: 20)
4. For name matching, prefer `CONTAINS` with `toLower()` for fuzzy matching
5. Use `collect()` for aggregating related entities into a single row
6. Avoid Cartesian products — always specify relationship patterns
7. **Always use Chinese relationship type names** — the database schema uses Chinese: 成员, 敌人, 盟友, 使用, 来自, 亲属, 使者
8. Search by either `name` (Chinese) or `name_en` (English) depending on the query language

## Common Cypher Keywords

| Keyword | Purpose |
|---|---|
| MATCH | Find patterns in the graph |
| OPTIONAL MATCH | Match patterns that may be absent (like LEFT JOIN) |
| WHERE | Filter results |
| WITH | Chain query parts, pass results forward |
| RETURN | Specify output columns |
| ORDER BY | Sort results |
| LIMIT / SKIP | Pagination |
| collect() | Aggregate values into a list |
| count() | Count matching rows |
| toLower() | Case-insensitive matching |
