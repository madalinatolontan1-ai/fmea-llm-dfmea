| Signal | Failure Effect | S | Failure Mode | Failure Cause | State | O | D | AP | Current Prevention Control(s) | Current Detection Control(s) | Datasheet Reference | Assumptions |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| VDD | Radar permanently loses CAN communication | 9 | Overvoltage | Regulator output overvoltage from resistor-divider error | Initial | 4 | 7 | High | Design review of supply schematic | None | Sec. 1.0 | None. |
| | | | | | Revision | 2 | 3 | Medium | Design review checklist | EOL supply verification | Sec. 1.0 | None. |
| | | | | Missing TVS clamp on VDD net | Initial | 5 | 6 | High | None credited | None credited | Not in datasheet | None. |
| | | | | | Revision | 2 | 2 | Low | TVS diode added | Transient immunity test | Not in datasheet | None. |
| | Radar temporarily loses CAN communication | 7 | Undervoltage | Insufficient decoupling capacitance | Initial | 5 | 6 | Medium | None credited | None credited | Sec. 2.2 | None. |
| | | | | | Revision | 2 | 3 | Low | Decoupling per guideline | Power-integrity review | Sec. 2.2 | None. |
| RX | Radar cannot receive any CAN data | 9 | No data received | RXD trace open circuit | Initial | 3 | 7 | High | None credited | None credited | Sec. 3.1 | None. |
| | | | | | Revision | 2 | 8 | Medium | Via/pad design rule | AOI/X-ray | Sec. 3.1 | None. |
| | Radar cannot receive any CAN data | 8 | No data received | RXD shorted to ground | Initial | 3 | 7 | High | Design rule check | None credited | Sec. 3.1 | None. |
| | | | | | Revision | 2 | 3 | Medium | DRC on RXD net | Functional test at EOL | Sec. 3.1 | None. |
