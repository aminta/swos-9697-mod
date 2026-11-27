# World 2026-27 transfer windows: sources (4.3)

Data: `notes/data/transfer-windows-2627.json` (dd/mm, +1 = next year), written into each pack.json by `tools/tw_apply.py` (last data step before the rc, on a copy of the release world). Gate: `tools/cal.py --release-gate WORLD_DIR` and `test_cal_rc_dir_windows`.
Source of 89 countries: FIFA TMS registration periods (inside.fifa.com/associations/<id>/snapshot, read 13/11/2026). fro: FSF player regulation 2024 edition (no 2026 edition found). kos: winter = 2025-26 pattern, summer PROVISIONAL (rule 29: no FFK / FIFA date found, the neighbouring federations' 1 Jul - 31 Aug assumed).

| id | country | summer | winter | status |
|---|---|---|---|---|
| alb | Albania | 01/07 - 31/08 | 01/01+1 - 01/02+1 | official |
| alg | Algeria | 01/07 - 31/08 | 01/01+1 - 01/02+1 | official |
| and | Andorra | 12/06 - 01/09 | 05/01+1 - 03/02+1 | official |
| arg | Argentina | 14/01 - 10/03 | 09/07 - 02/09 | official |
| arm | Armenia | 21/06 - 12/09 | 01/02+1 - 28/02+1 | official |
| aus | Australia | 24/06 - 15/09 | 12/01+1 - 08/02+1 | official |
| aut | Austria | 23/06 - 03/09 | 03/01+1 - 08/02+1 | official |
| aze | Azerbaijan | 19/06 - 10/09 | 14/01+1 - 10/02+1 | official |
| bel | Belgium | 17/06 - 03/09 | 02/01+1 - 03/02+1 | official |
| bih | Bosnia-Herzegovina | 13/06 - 04/09 | 09/01+1 - 05/02+1 | official |
| blr | Belarus | 12/01 - 19/03 | 29/06 - 09/08 | official |
| bol | Bolivia | 01/01 - 20/03 | 04/07 - 31/07 | official |
| bra | Brazil | 05/01 - 03/03 | 20/07 - 11/09 | official |
| bul | Bulgaria | 29/06 - 08/09 | 18/01+1 - 25/02+1 | official |
| can | Canada | 30/01 - 16/04 | 17/07 - 20/08 | official |
| chi | Chile | 12/01 - 15/03 | 29/06 - 16/08 | official |
| chn | China | 01/01 - 06/03 | 18/06 - 22/07 | official |
| col | Colombia | 01/01 - 06/03 | 13/07 - 10/08 | official |
| crc | Costa Rica | 07/07 - 17/09 | 05/01+1 - 04/02+1 | official |
| cro | Croatia | 27/06 - 07/09 | 10/01+1 - 17/02+1 | official |
| cyp | Cyprus | 21/06 - 09/09 | 01/01+1 - 31/01+1 | official |
| cze | Czech Republic | 21/06 - 08/09 | 16/01+1 - 12/02+1 | official |
| den | Denmark | 15/06 - 02/09 | 01/01+1 - 01/02+1 | official |
| ecu | Ecuador | 20/01 - 16/03 | 30/06 - 24/08 | official |
| egy | Egypt | 21/06 - 15/08 | 01/01+1 - 18/02+1 | official |
| eng | England | 15/06 - 01/09 | 01/01+1 - 01/02+1 | official |
| esp | Spain | 01/07 - 01/09 | 02/01+1 - 01/02+1 | official |
| est | Estonia | 01/01 - 05/03 | 01/07 - 17/08 | official |
| fin | Finland | 04/02 - 31/03 | 30/06 - 24/08 | official |
| fra | France | 15/06 - 01/09 | 01/01+1 - 01/02+1 | official |
| fro | Faroe Islands | 08/01 - 15/03 | 15/06 - 12/07 | federation regulation (2024 edition; no 2026 edition found) |
| geo | Georgia | 01/01 - 11/03 | 22/06 - 02/08 | official |
| ger | Germany | 01/07 - 01/09 | 01/01+1 - 01/02+1 | official |
| gha | Ghana | 01/06 - 20/08 | 01/01+1 - 31/01+1 | official |
| gib | Gibraltar | 12/06 - 01/09 | 04/01+1 - 02/02+1 | official |
| gre | Greece | 01/07 - 15/09 | 02/01+1 - 05/02+1 | official |
| gua | Guatemala | 01/07 - 22/09 | 04/01+1 - 31/01+1 | official |
| hon | Honduras | 03/06 - 21/08 | 01/01+1 - 31/01+1 | official |
| hun | Hungary | 15/06 - 03/09 | 15/01+1 - 14/02+1 | official |
| ind | India | 12/06 - 31/08 | 01/01+1 - 31/01+1 | official |
| irl | Republic of Ireland | 01/01 - 22/02 | 01/07 - 28/07 | official |
| irn | Iran | 21/06 - 26/08 | 20/12 - 25/01+1 | official |
| isl | Iceland | 05/02 - 29/04 | 16/07 - 12/08 | official |
| isr | Israel | 29/06 - 16/09 | 11/01+1 - 10/02+1 | official |
| ita | Italy | 29/06 - 01/09 | 28/12 - 01/02+1 | official |
| jpn | Japan | 29/06 - 16/09 | 01/02+1 - 03/03+1 | official |
| kaz | Kazakhstan | 19/01 - 03/04 | 10/06 - 16/07 | official |
| kor | South Korea | 16/01 - 26/03 | 09/07 - 19/08 | official |
| kos | Kosovo | 01/07 - 31/08 | 01/01+1 - 31/01+1 | PROVISIONAL (rule 29): winter = 2025-26 pattern; summer = th |
| ksa | Saudi Arabia | 22/07 - 12/10 | 03/01+1 - 31/01+1 | official |
| lie | Liechtenstein | 01/07 - 08/09 | 15/01+1 - 15/02+1 | official |
| ltu | Lithuania | 07/01 - 18/03 | 15/06 - 15/07 | official |
| lux | Luxembourg | 15/06 - 31/08 | 05/01+1 - 01/02+1 | official |
| lva | Latvia | 15/01 - 13/03 | 25/06 - 14/08 | official |
| mar | Morocco | 01/07 - 15/09 | 01/01+1 - 31/01+1 | official |
| mda | Moldova | 11/06 - 01/09 | 10/02+1 - 10/03+1 | official |
| mex | Mexico | 02/07 - 11/09 | 01/01+1 - 09/02+1 | official |
| mkd | North Macedonia | 15/06 - 06/09 | 15/01+1 - 11/02+1 | official |
| mlt | Malta | 12/06 - 31/08 | 06/01+1 - 05/02+1 | official |
| mne | Montenegro | 08/06 - 06/08 | 17/01+1 - 13/02+1 | official |
| ned | Netherlands | 22/06 - 02/09 | 04/01+1 - 02/02+1 | official |
| nir | Northern Ireland | 15/06 - 01/09 | 01/01+1 - 01/02+1 | official |
| nor | Norway | 30/01 - 31/03 | 14/07 - 02/09 | official |
| nzl | New Zealand | 24/06 - 15/09 | 12/01+1 - 08/02+1 | official |
| pan | Panama | 01/01 - 09/03 | 06/07 - 18/08 | official |
| par | Paraguay | 12/01 - 13/03 | 13/07 - 28/08 | official |
| per | Peru | 05/01 - 15/03 | 01/07 - 11/08 | official |
| pol | Poland | 01/07 - 09/09 | 18/01+1 - 27/02+1 | official |
| por | Portugal | 01/07 - 15/09 | 04/01+1 - 06/02+1 | official |
| qat | Qatar | 14/06 - 03/09 | 04/01+1 - 02/02+1 | official |
| rou | Romania | 16/06 - 07/09 | 12/01+1 - 08/02+1 | official |
| rsa | South Africa | 01/07 - 21/09 | 04/01+1 - 01/02+1 | official |
| rus | Russia | 19/06 - 10/09 | 22/01+1 - 18/02+1 | official |
| sco | Scotland | 15/06 - 03/09 | 05/01+1 - 04/02+1 | official |
| slv | El Salvador | 01/07 - 11/09 | 05/01+1 - 04/02+1 | official |
| smr | San Marino | 11/06 - 02/09 | 04/01+1 - 31/01+1 | official |
| srb | Serbia | 02/07 - 18/09 | 15/01+1 - 12/02+1 | official |
| sui | Switzerland | 01/07 - 08/09 | 15/01+1 - 15/02+1 | official |
| sur | Suriname | 30/06 - 31/08 | 01/01+1 - 01/02+1 | official |
| svk | Slovakia | 22/06 - 13/09 | 25/01+1 - 21/02+1 | official |
| svn | Slovenia | 19/06 - 07/09 | 16/01+1 - 15/02+1 | official |
| swe | Sweden | 29/01 - 25/03 | 07/07 - 31/08 | official |
| tpe | Taiwan | 25/05 - 20/07 | 14/12 - 11/01+1 | official |
| tun | Tunisia | 01/07 - 20/09 | 02/01+1 - 31/01+1 | official |
| tur | Turkey | 22/06 - 04/09 | 01/01+1 - 05/02+1 | official |
| uae | United Arab Emirates | 13/07 - 28/09 | 06/01+1 - 08/02+1 | official |
| ukr | Ukraine | 01/07 - 04/09 | 26/01+1 - 12/03+1 | official |
| uru | Uruguay | 01/01 - 25/02 | 08/07 - 01/09 | official |
| usa | United States | 26/01 - 26/03 | 13/07 - 02/09 | official |
| ven | Venezuela | 07/01 - 16/03 | 15/07 - 25/08 | official |
| wal | Wales | 15/06 - 01/09 | 01/01+1 - 01/02+1 | official |
