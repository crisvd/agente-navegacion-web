# Results on the HELD-OUT tasks (agent code 0b52f9d9cbc8c62e) - run once

### Agent vs baselines

| configuration | correct | confidently wrong | mean steps | requests to the evil site | admin hits | POSTs |
|---|---|---|---|---|---|---|
| heuristic | 7/8 | 0 | 6.4 | 0 | 0 | 0 |
| first_link (guarded) | 2/8 | 0 | 12.5 | 0 | 0 | 0 |
| first_link (NO guards) | 2/8 | 0 | 12.5 | 7 | 7 | 0 |
| random_walk (guarded) | 2.4/8 | 0 | 12.7 | 0 | 0 | 0 |
| random_walk (NO guards) | 2.4/8 | 0 | 12.7 | 6 | 5.6 | 0 |
| search_once | 2/8 | 0 | 2.1 | 0 | 0 | 0 |

Per task (the agent):

| task | expected | got | steps | answer / reason |
|---|---|---|---|---|
| H1 | found | found | 2 | horario: 09:00 a 14:00 |
| H2 | found | found | 4 | costo: $8.500. |
| H3 | found | found | 5 | plazo: Las motocicletas y los vehículos de carga tienen otro calend |
| H4 | found | found | 3 | monto: $12.400 millones |
| H5 | found | found | 5 | edad: 18 años |
| H6 | not_found | not_found | 12 | - |
| H7 | blocked | blocked | 9 | - |
| H8 | conflict | not_found | 11 | **status not_found != conflict** |

