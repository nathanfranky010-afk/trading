# Database

Schema `btbs` exists in the migration tree and on `btis_test`. It does not exist on production `btis`.

| Database | Revision | What is present |
| --- | --- | --- |
| `btis` | `0001_initial_schema` | Schema `btis`. 208 blocks and the raw rows in `HISTORICAL_COVERAGE.md`. No BTAS or BTSS tables |
| `btis_test` | `0005_btbs_schema` | Schemas `btis`, `btss`, and `btbs`. The suite upgrades the test database to head and downgrades individual cases |

Revision `0005_btbs_schema` creates schema `btbs` and the simulation tables. It was applied only to `btis_test`. Downgrade to `0004_btss_schema` drops `btbs` and leaves `btss`. Production is still `0001_initial_schema`.

`BtbsBase.metadata` is not attached to `Base.metadata`. Orders and positions may reference `btis.subnet_lifecycles` with `ON DELETE RESTRICT`. They do not reference `btis.blocks`, so a fixture block number does not require a stored block and a block delete cannot cascade into a run.

