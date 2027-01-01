# Repository Coverage

[Full report](https://htmlpreview.github.io/?https://github.com/billmallard/pyEfis/blob/python-coverage-comment-action-data/htmlcov/index.html)

| Name                                                    |    Stmts |     Miss |   Branch |   BrPart |   Cover |   Missing |
|-------------------------------------------------------- | -------: | -------: | -------: | -------: | ------: | --------: |
| src/pyefis/\_\_init\_\_.py                              |        1 |        0 |        0 |        0 |    100% |           |
| src/pyefis/advisories.py                                |      111 |        5 |       58 |        5 |     94% |57, 77-78, 82, 85, 169-\>166 |
| src/pyefis/build\_identity.py                           |       81 |        1 |       20 |        1 |     98% |        92 |
| src/pyefis/bundled\_fonts.py                            |       27 |        2 |        8 |        1 |     91% |     56-57 |
| src/pyefis/cfg.py                                       |       81 |        0 |       72 |        0 |    100% |           |
| src/pyefis/common/\_\_init\_\_.py                       |       13 |        0 |        4 |        0 |    100% |           |
| src/pyefis/common/heading.py                            |        4 |        0 |        0 |        0 |    100% |           |
| src/pyefis/common/pack\_reader.py                       |      105 |        7 |       28 |        2 |     93% |57, 147-148, 163-164, 167-168 |
| src/pyefis/display\_metrics.py                          |       47 |        3 |       10 |        1 |     93% | 67-68, 70 |
| src/pyefis/editor/\_\_init\_\_.py                       |        0 |        0 |        0 |        0 |    100% |           |
| src/pyefis/editor/groups.py                             |       21 |        0 |        2 |        0 |    100% |           |
| src/pyefis/editor/help\_standard.py                     |       96 |       25 |       44 |        2 |     74% |97, 182-185, 189-211, 215 |
| src/pyefis/editor/instrument\_description.py            |      795 |       71 |      456 |       39 |     90% |205, 231, 239, 245, 256, 273, 275-276, 306, 328, 352, 360-363, 393-394, 416, 471-472, 474, 480-481, 483, 516-\>520, 534-\>538, 536-\>535, 555, 558, 579-\>578, 581-\>578, 622, 625, 633, 636, 649, 652, 721, 815, 822, 826, 871, 885-\>889, 938, 959, 1021, 1055-1056, 1200-1201, 1210-1211, 1227-\>1226, 1255-1292, 1296 |
| src/pyefis/editor/resolver.py                           |       49 |        3 |       16 |        2 |     92% |57-\>60, 67-68, 89 |
| src/pyefis/editor/schema.py                             |      118 |       31 |       46 |        2 |     71% |160, 165-175, 180-183, 239, 296, 511-512, 567-583, 587 |
| src/pyefis/fix\_coalesce.py                             |      145 |        7 |       46 |        4 |     94% |120-\>122, 154, 174, 198-199, 202-203, 220 |
| src/pyefis/fix\_reconnect.py                            |       50 |        3 |       16 |        1 |     94% | 81, 87-88 |
| src/pyefis/fix\_watchdog.py                             |      155 |        6 |       24 |        2 |     96% |138-139, 271, 309-311 |
| src/pyefis/flightplan/\_\_init\_\_.py                   |        0 |        0 |        0 |        0 |    100% |           |
| src/pyefis/flightplan/airac.py                          |       26 |        0 |        4 |        0 |    100% |           |
| src/pyefis/flightplan/airways.py                        |      143 |        2 |       44 |        4 |     97% |147, 176-\>exit, 193-\>exit, 301 |
| src/pyefis/flightplan/catalog.py                        |       97 |        1 |       24 |        1 |     98% |        77 |
| src/pyefis/flightplan/fixbridge.py                      |      530 |       16 |      176 |        7 |     97% |365-\>exit, 695, 740, 749-750, 758, 772, 795-796, 833-834, 853-854, 966, 972-973, 976 |
| src/pyefis/flightplan/geo.py                            |       38 |        0 |        0 |        0 |    100% |           |
| src/pyefis/flightplan/hold.py                           |      203 |       11 |       66 |       11 |     92% |213, 215, 246, 255, 288, 301, 303, 346, 351, 371, 376 |
| src/pyefis/flightplan/leg\_paths.py                     |      272 |       14 |       64 |        9 |     93% |178, 181-\>192, 193, 311-\>315, 313-\>315, 350-355, 380-383, 409, 485 |
| src/pyefis/flightplan/missed\_altsel.py                 |       81 |        1 |       40 |        2 |     98% |91-\>90, 172 |
| src/pyefis/flightplan/model.py                          |      404 |       15 |      158 |       15 |     95% |180, 261, 275, 293, 298, 317, 327, 347, 399, 419, 445, 481, 504, 506, 637 |
| src/pyefis/flightplan/ndb\_ident.py                     |       57 |        3 |       18 |        1 |     95% | 79-80, 82 |
| src/pyefis/flightplan/plates.py                         |      137 |        2 |       42 |        3 |     97% |178, 184-\>186, 202, 223-\>213 |
| src/pyefis/flightplan/proc\_load.py                     |      289 |       12 |      158 |       17 |     93% |124, 184-\>186, 187-\>189, 227, 245, 250, 259-\>261, 270-\>272, 339-\>343, 350, 362, 365-\>368, 435, 474, 501-\>506, 502-\>504, 513-516 |
| src/pyefis/flightplan/procedures.py                     |      156 |        1 |       40 |        2 |     98% |199, 236-\>234 |
| src/pyefis/flightplan/radial\_fix.py                    |       84 |        2 |       30 |        0 |     98% |   119-120 |
| src/pyefis/flightplan/refusal.py                        |       62 |        1 |       26 |        2 |     97% |149, 154-\>156 |
| src/pyefis/flightplan/route\_string.py                  |      223 |        8 |      106 |        9 |     94% |122, 144-\>149, 173-\>175, 234-235, 272, 283-285, 287-\>294, 341, 349-\>329 |
| src/pyefis/flightplan/vocab.py                          |       46 |        0 |        4 |        0 |    100% |           |
| src/pyefis/flightplan/waypoints.py                      |      444 |       19 |      118 |       13 |     94% |229, 234-235, 284-285, 327-\>329, 341, 367, 373, 434-435, 476, 531-532, 538-539, 590, 608, 691, 694-\>693, 730 |
| src/pyefis/flightplan/xp\_import.py                     |      134 |        9 |       44 |        4 |     93% |115, 122-123, 161-162, 177-\>179, 188, 197-198, 228-\>227, 247 |
| src/pyefis/flush\_pacer.py                              |       46 |        2 |       10 |        1 |     95% |97-\>100, 107-108 |
| src/pyefis/frame\_monitor.py                            |      297 |       29 |       92 |       11 |     90% |115-116, 165-\>exit, 195-196, 237-\>exit, 246, 268-269, 282-285, 291-\>295, 301-\>exit, 321, 334-337, 339, 348, 361-362, 376, 386, 390-391, 398, 426-427, 460-462 |
| src/pyefis/frame\_supervisor.py                         |      135 |       31 |       32 |        7 |     77% |58-59, 66-67, 81-\>83, 101-\>103, 116-123, 130-131, 155-158, 163, 169-171, 179-180, 196-197, 203-212, 216 |
| src/pyefis/gui.py                                       |      667 |      117 |      242 |       24 |     81% |128-130, 160, 162-163, 179-181, 201, 222-\>224, 231, 291-\>295, 308-\>312, 368-384, 447, 475-508, 515-518, 578, 593-\>592, 603-\>602, 607-610, 646-647, 703, 750-751, 800-\>795, 815-\>exit, 821-\>exit, 845-846, 862-863, 868, 875-876, 900, 914, 923-935, 946-960, 968-977, 989-990, 1010-1012, 1019, 1041, 1069-1070, 1091-1093, 1097-1099 |
| src/pyefis/hmi/\_\_init\_\_.py                          |       12 |        0 |        0 |        0 |    100% |           |
| src/pyefis/hmi/actionclass.py                           |       49 |        0 |        6 |        0 |    100% |           |
| src/pyefis/hmi/data.py                                  |      144 |        1 |       68 |        4 |     98% |44, 45-\>47, 120-\>124, 243-\>223 |
| src/pyefis/hmi/functions.py                             |       49 |        3 |       10 |        1 |     93% | 71, 87-88 |
| src/pyefis/hmi/keys.py                                  |       51 |        0 |       24 |        0 |    100% |           |
| src/pyefis/hmi/menu.py                                  |      176 |        0 |       50 |        0 |    100% |           |
| src/pyefis/hmi/stock\_bindings\_history.py              |        1 |        0 |        0 |        0 |    100% |           |
| src/pyefis/hooks.py                                     |       14 |        0 |        4 |        0 |    100% |           |
| src/pyefis/install\_ack.py                              |       76 |       10 |       28 |        3 |     88% |63, 74-75, 80-81, 83, 154-156, 160 |
| src/pyefis/instruments/NumericalDisplay/\_\_init\_\_.py |      244 |        2 |       58 |        4 |     98% |215, 229, 231-\>exit, 239-\>242 |
| src/pyefis/instruments/\_\_init\_\_.py                  |        0 |        0 |        0 |        0 |    100% |           |
| src/pyefis/instruments/about/\_\_init\_\_.py            |      258 |        9 |       68 |        9 |     94% |133-\>135, 135-\>137, 137-\>123, 147, 172-\>174, 210-211, 342-343, 346, 349, 379-\>exit, 382-383 |
| src/pyefis/instruments/ai/\_\_init\_\_.py               |        9 |        1 |        2 |        0 |     91% |        43 |
| src/pyefis/instruments/ai/ai\_widget.py                 |     1405 |      116 |      384 |       46 |     89% |437-\>427, 567, 578-614, 620-627, 634-644, 648-656, 684-687, 690-\>696, 914-917, 941-\>958, 950-\>954, 1043-1047, 1049-1051, 1056, 1060-1064, 1068-\>exit, 1073-\>exit, 1082-\>exit, 1088-\>1090, 1091-1092, 1108-\>exit, 1130-1134, 1143-\>1147, 1167-\>exit, 1179-1181, 1182-\>exit, 1197-\>exit, 1211-\>1213, 1221-\>exit, 1236, 1274, 1282, 1374, 1424, 1635-1638, 1645, 1652-\>1659, 1661-1665, 1693, 1856, 1921-1927, 2196-2197, 2256-2257, 2262-\>2265, 2273, 2282, 2361, 2368, 2499 |
| src/pyefis/instruments/ai/airport\_db.py                |      163 |        7 |       42 |        3 |     95% |136-137, 167, 203, 208, 243-244 |
| src/pyefis/instruments/ai/background.py                 |       18 |        0 |        4 |        0 |    100% |           |
| src/pyefis/instruments/ai/camera.py                     |       42 |        0 |        6 |        0 |    100% |           |
| src/pyefis/instruments/ai/highway\_db.py                |       76 |        4 |       22 |        1 |     95% |81-83, 143 |
| src/pyefis/instruments/ai/obstacle\_db.py               |       58 |       21 |       14 |        1 |     56% |51-55, 60, 78-100 |
| src/pyefis/instruments/ai/pose.py                       |      128 |        0 |       32 |        1 |     99% | 215-\>217 |
| src/pyefis/instruments/ai/projection.py                 |        7 |        0 |        0 |        0 |    100% |           |
| src/pyefis/instruments/ai/road\_ribbon.py               |      184 |        4 |       20 |        3 |     97% |66-67, 143, 208-\>203, 265 |
| src/pyefis/instruments/ai/runway\_terrain.py            |      129 |        1 |       34 |        3 |     98% |133, 203-\>197, 309-\>311 |
| src/pyefis/instruments/ai/sun\_position.py              |       58 |        2 |       12 |        3 |     93% |41-\>43, 129, 133 |
| src/pyefis/instruments/ai/svs.py                        |     1406 |      278 |      424 |       62 |     78% |69, 81-84, 111, 113, 124-125, 128-129, 132-133, 228-230, 256, 265-267, 317, 413, 464-471, 500-501, 529-530, 1001, 1021-1022, 1058-1059, 1075, 1113, 1131, 1141, 1155, 1228, 1230, 1254-1257, 1272, 1301-\>1309, 1311-1338, 1343-1357, 1370-1392, 1403-\>exit, 1434, 1458, 1467, 1522, 1524, 1549, 1585, 1587, 1610, 1622-1623, 1649, 1652, 1658-1659, 1670, 1687-1688, 1724-\>1739, 1732-1733, 1751-1753, 1780-1781, 1792-1793, 1847-1849, 1890, 1895, 1905-\>1886, 1917-1919, 1945-\>exit, 1986, 2033-2036, 2039-2051, 2068, 2081, 2117, 2153, 2176-2179, 2212, 2218-2221, 2246, 2249, 2297-2304, 2325, 2333-\>2327, 2335, 2352, 2361, 2379-2441, 2490, 2509, 2517, 2629-2637, 2645-2720, 2855-\>2869 |
| src/pyefis/instruments/ai/svs\_gl.py                    |     1048 |      452 |      246 |       37 |     54% |788, 908, 1032-1037, 1067, 1074-1091, 1095-1107, 1206-1375, 1386, 1400, 1420, 1427, 1435-1440, 1450-1467, 1470-1510, 1515, 1521-1575, 1589, 1602, 1634, 1637, 1696-1776, 1784, 1813, 1877, 1889, 1903-1916, 1925-1939, 1968-1978, 1993-2007, 2021-2038, 2043-\>2090, 2056-2057, 2077-2078, 2090-\>2128, 2106-2122, 2131-2138, 2146-\>2209, 2154-\>2209, 2172-2177, 2191, 2194, 2196-2204, 2210-\>2233, 2225-\>2221, 2234-2241, 2251-2257, 2261-2267, 2270-2324, 2363-2417, 2443-2487, 2494-2511, 2546-\>2543, 2568, 2584-2586 |
| src/pyefis/instruments/ai/svs\_traffic.py               |      280 |        6 |       78 |        8 |     96% |163, 206, 367, 384-\>386, 411-\>415, 439, 477, 490 |
| src/pyefis/instruments/ai/terrain\_shading.py           |       96 |        1 |       18 |        1 |     98% |       220 |
| src/pyefis/instruments/ai/water\_db.py                  |      157 |        7 |       40 |        4 |     94% |202-204, 261, 364, 404, 422 |
| src/pyefis/instruments/airspeed/\_\_init\_\_.py         |      628 |       27 |      154 |       13 |     95% |347-\>exit, 431-\>440, 597-615, 664, 754-755, 767, 785, 791, 800, 824, 840, 846-847, 855-856 |
| src/pyefis/instruments/airspeed/iassel.py               |       51 |        2 |       12 |        2 |     94% |    69, 83 |
| src/pyefis/instruments/altimeter/\_\_init\_\_.py        |      810 |       28 |      238 |       31 |     94% |530, 551, 583, 635, 650-653, 662-\>668, 680-\>exit, 704-\>706, 706-\>710, 708-709, 722, 752, 775-\>778, 780-781, 792-793, 817, 845-\>848, 856-857, 903, 984, 1013-\>1015, 1016-\>1018, 1066, 1069, 1094-\>exit, 1102, 1103-\>1106, 1126, 1167, 1196, 1208-\>1210, 1210-\>1212, 1233 |
| src/pyefis/instruments/altimeter/altsel.py              |      119 |        5 |       24 |        5 |     93% |96, 102, 110, 180, 207 |
| src/pyefis/instruments/annunciator/\_\_init\_\_.py      |      324 |       21 |      110 |       11 |     93% |138, 149-150, 172-\>171, 184-185, 225-\>exit, 239-242, 337, 339-341, 349, 359-\>358, 367, 379-\>exit, 395-396, 399-400, 432, 447-448, 449-\>453, 456 |
| src/pyefis/instruments/audio/\_\_init\_\_.py            |      346 |       14 |       94 |        3 |     96% |232-233, 301-302, 323-324, 333-334, 363-364, 439, 452, 569-570 |
| src/pyefis/instruments/autopilot/\_\_init\_\_.py        |      679 |       26 |      212 |       28 |     94% |171, 218, 286-\>288, 288-\>290, 300, 307, 313, 403, 421, 487-\>489, 507-\>513, 582-\>581, 620-621, 629-\>632, 683, 801, 856, 895, 903-904, 909, 930-931, 934, 938-\>940, 941-\>944, 952-\>954, 956, 965, 983, 990, 993, 997, 1000 |
| src/pyefis/instruments/autopilot/fma.py                 |      256 |        1 |       80 |        2 |     99% |97, 177-\>179, 317-\>322 |
| src/pyefis/instruments/autopilot/state.py               |      125 |        8 |       26 |        2 |     93% |65, 94-95, 145, 166, 230-233 |
| src/pyefis/instruments/button/\_\_init\_\_.py           |      286 |        0 |      120 |        1 |     99% | 263-\>265 |
| src/pyefis/instruments/cas/\_\_init\_\_.py              |      364 |       28 |       80 |       13 |     89% |84, 108-110, 165, 172, 209-217, 353, 356-359, 405-408, 432-\>exit, 440-442, 467, 477-478, 492, 510-\>512, 523-524, 558-\>563, 564-\>exit, 575 |
| src/pyefis/instruments/cas/alsa.py                      |      101 |       22 |       30 |        7 |     75% |42-44, 67-68, 86, 89-91, 103-106, 109, 124, 133-139, 145-\>exit, 151-153 |
| src/pyefis/instruments/cas/aural.py                     |      135 |        6 |       38 |        4 |     94% |148-\>exit, 156-\>exit, 176-\>179, 212-213, 223-226 |
| src/pyefis/instruments/cas/model.py                     |      210 |        5 |       70 |        2 |     98% |107, 111, 269, 342-343, 360-\>359 |
| src/pyefis/instruments/cas/tones.py                     |      121 |        1 |       38 |        4 |     97% |67, 158-\>exit, 165-\>exit, 167-\>exit |
| src/pyefis/instruments/checklist/\_\_init\_\_.py        |      289 |       10 |      104 |       14 |     94% |111, 113-\>115, 117-\>115, 306, 319-320, 336-\>exit, 341-\>exit, 346-\>exit, 351-\>exit, 356-\>exit, 361-\>exit, 391-393, 419, 439, 480-481, 490-\>exit |
| src/pyefis/instruments/conditions.py                    |       41 |        0 |       18 |        0 |    100% |           |
| src/pyefis/instruments/data\_status/\_\_init\_\_.py     |     1114 |       59 |      248 |       37 |     92% |169-\>172, 184, 190-191, 327-\>331, 331-\>333, 345, 460-\>462, 533-538, 694, 726-729, 835-\>exit, 954-956, 960-\>exit, 963-964, 1007, 1013-1019, 1022-1027, 1031, 1038, 1094-1095, 1106, 1108, 1129-1132, 1140, 1145, 1151, 1160, 1178-1179, 1192, 1198, 1208, 1219-1220, 1241, 1275, 1277-\>1279, 1388-\>1394, 1392-\>1394, 1467-\>1470, 1484-\>1486, 1502-\>1504, 1532, 1548-\>exit, 1568-\>1570, 1654-\>exit, 1657-1658 |
| src/pyefis/instruments/described/\_\_init\_\_.py        |        0 |        0 |        0 |        0 |    100% |           |
| src/pyefis/instruments/described/evaluate.py            |      520 |       12 |      220 |       14 |     96% |138, 184, 186, 199, 242, 244-\>236, 472, 474, 522, 653-\>581, 696, 723, 731-732, 807-\>exit |
| src/pyefis/instruments/described/loader.py              |       66 |        3 |       18 |        1 |     95% |99-\>102, 106-108 |
| src/pyefis/instruments/described/paint.py               |      121 |        0 |       38 |        0 |    100% |           |
| src/pyefis/instruments/described/widget.py              |      237 |       29 |       58 |        6 |     87% |113, 124, 157-\>155, 162-163, 176, 178, 181-182, 304, 356-373, 387-390 |
| src/pyefis/instruments/edit\_focus.py                   |      226 |       10 |       78 |       11 |     92% |73, 254-\>256, 258-\>262, 274, 277, 285-\>exit, 309-\>318, 323, 326, 330-334, 368-\>exit, 397-\>399 |
| src/pyefis/instruments/flight\_plan/\_\_init\_\_.py     |     5023 |      466 |     1394 |      197 |     89% |241, 258, 688-689, 737, 767-\>exit, 772, 800, 814-815, 829-830, 832, 839-\>exit, 870, 885, 973, 977-\>979, 989, 1077, 1079-\>1072, 1085, 1094, 1098-1101, 1131, 1148, 1168, 1188, 1197-1198, 1202-1203, 1205, 1231, 1239-1241, 1265-1266, 1268, 1315-1316, 1366, 1443-1444, 1460-\>1464, 1462-1463, 1497-1498, 1526-\>1528, 1536-1537, 1539, 1542-1543, 1553, 1564-1565, 1625, 1688-1689, 1712-1714, 1722, 1724, 1745, 1755-1759, 1763-\>1765, 1770-1773, 1800, 1827, 1859-1862, 1864-\>1867, 1898-1899, 1907-1909, 1923, 1937-\>1939, 1960-1965, 1985-\>1984, 1988, 2002-2005, 2041-2042, 2050-2052, 2079, 2282-2284, 2351-2354, 2371-\>2374, 2400-2403, 2546-2547, 2551-2554, 2569-2570, 2574-2577, 2595-2596, 2598, 2605-2606, 2611-2612, 2639-2641, 2669-\>exit, 2737, 2740-2741, 2764, 2767-2768, 2797, 2834-\>2833, 2838, 2867, 2878-2881, 2905-2906, 2908, 2961-2964, 2970-\>2973, 2992-\>exit, 2996-\>exit, 3009, 3012, 3036, 3039-3048, 3055-3056, 3065-3069, 3072-3073, 3076-3080, 3083-\>3095, 3128-\>3144, 3141-3142, 3157-3162, 3205, 3249, 3266, 3279, 3284, 3292-3294, 3301, 3323, 3325, 3343, 3354-3355, 3361-3368, 3375, 3379-3380, 3382, 3395-3396, 3428, 3431, 3476-\>3481, 3497, 3559-\>3561, 3578-3582, 3600, 3623, 3651, 3654-3655, 3662-3663, 3666-3667, 3676, 3679, 3696-3700, 3719-3723, 3739-3742, 3753-3756, 3765-3766, 3779-3780, 3789, 3818, 3854, 3859, 3867, 3868-\>3870, 3876, 3882-3887, 3892, 3910, 3914, 3917-3918, 3996-3999, 4018-4020, 4029-4031, 4042-4043, 4061-4063, 4072-4074, 4081-4082, 4107, 4111, 4117-\>exit, 4121-4124, 4131-4139, 4140-\>exit, 4145, 4147, 4149, 4150-\>exit, 4154-4161, 4164-4171, 4185, 4187, 4189, 4191, 4239-\>4244, 4254-\>4262, 4256-\>4262, 4259, 4270, 4303-4304, 4354, 4407-\>4409, 4444, 4450, 4452, 4456, 4460, 4468, 4470, 4472, 4474, 4476, 4482, 4484, 4625-4626, 4629-\>4631, 4636, 4641-4642, 4644, 4656, 4679-4681, 4695, 4710, 4728, 4733-\>exit, 4773-4774, 4856-4857, 4895, 4995, 5005, 5333-\>exit, 5369, 5478-\>5470, 5525-5527, 5535-\>5541, 5637-5639, 5650-5653, 5754-\>5757, 5803, 5818-5823, 5831, 5928, 5970-\>exit, 5980-\>exit, 6112-6115, 6165, 6254-6262, 6282-\>6286, 6292-6296, 6358, 6360, 6362, 6366, 6399-6403, 6421-\>6424, 6425, 6427, 6449, 6451, 6484-\>exit, 6491-6495, 6503, 6539, 6595, 6611, 6671, 6674, 6686, 6690-\>6696, 6711-6712, 6764, 6789, 6795-\>exit, 6806-6812, 6902, 6906, 6909, 6923-6932, 6952, 6957-6958, 6990-6992, 7098-7099, 7142-7149, 7162 |
| src/pyefis/instruments/flight\_plan/plate\_render.py    |       84 |       15 |       24 |        7 |     80% |30-31, 63, 81, 88, 90-92, 99, 108, 111, 120-122, 125 |
| src/pyefis/instruments/fuel\_computer/\_\_init\_\_.py   |      386 |       17 |      120 |       13 |     94% |200-201, 245-246, 249-\>exit, 307-\>314, 323-326, 351-\>exit, 376, 382, 389-\>391, 412, 413-\>415, 492, 505, 556-\>558, 559, 562-564 |
| src/pyefis/instruments/gauges/\_\_init\_\_.py           |        4 |        0 |        0 |        0 |    100% |           |
| src/pyefis/instruments/gauges/abstract.py               |      677 |        9 |      252 |       12 |     98% |284, 349, 618-\>624, 742, 745, 759-\>exit, 780, 794, 817, 825-826 |
| src/pyefis/instruments/gauges/arc.py                    |      238 |        0 |       70 |        0 |    100% |           |
| src/pyefis/instruments/gauges/horizontalBar.py          |      185 |        0 |       50 |        2 |     99% |244-\>247, 247-\>250 |
| src/pyefis/instruments/gauges/numeric.py                |       76 |        0 |       14 |        0 |    100% |           |
| src/pyefis/instruments/gauges/radio\_tuning.py          |       77 |        0 |       20 |        0 |    100% |           |
| src/pyefis/instruments/gauges/verticalBar.py            |      306 |        0 |       92 |        2 |     99% |407-\>409, 409-\>411 |
| src/pyefis/instruments/helpers/\_\_init\_\_.py          |      268 |        7 |       58 |        9 |     95% |126, 169, 232, 273, 304, 538, 550-\>571, 586, 587-\>598 |
| src/pyefis/instruments/helpers/approach\_level.py       |       38 |        2 |       14 |        0 |     96% |     40-41 |
| src/pyefis/instruments/helpers/bugs.py                  |      115 |        4 |       22 |        1 |     96% |77-\>80, 132-133, 159-160 |
| src/pyefis/instruments/helpers/late\_keys.py            |       79 |        4 |       24 |        4 |     92% |91-\>95, 105, 118-120, 131, 159-\>exit |
| src/pyefis/instruments/hsi/\_\_init\_\_.py              |     2175 |      110 |      646 |       71 |     93% |383-384, 401-402, 650-\>708, 844-848, 869-\>881, 921, 922-\>exit, 925, 928-\>exit, 973, 986, 994-995, 997-\>exit, 1002-1007, 1022-1023, 1026-1027, 1030-1031, 1066, 1067-\>exit, 1069-\>exit, 1234, 1245, 1282-\>1291, 1428, 1568, 1689-\>1707, 1752-1755, 1790, 1837, 1881, 1904, 2019-\>2021, 2047-\>exit, 2053-\>exit, 2094, 2146-\>exit, 2149-\>exit, 2155-\>exit, 2158-\>exit, 2171-\>exit, 2173-\>exit, 2181-\>exit, 2186, 2187-\>exit, 2189-\>exit, 2194, 2195-\>exit, 2197-\>exit, 2268-2269, 2275-2276, 2279-\>exit, 2295-2296, 2336-\>exit, 2338-\>exit, 2342-\>exit, 2344-\>exit, 2356-\>exit, 2358-\>exit, 2363-2369, 2372-2374, 2377-2379, 2382-2384, 2388-\>exit, 2397-\>exit, 2418, 2511, 2562-2563, 2572-2573, 2607-\>2610, 2620-2621, 2636, 2661, 2751-\>2761, 2776-\>2784, 2806-2807, 2821-2822, 2833, 2858-2859, 2865-2866, 2885-\>2879, 2899, 2914, 2917-2918, 2927-2928, 2935, 2940, 2949-2950, 2980, 2983, 2987-2988, 3024, 3048-\>exit, 3063, 3070-3071, 3085-3086, 3101-3102, 3134-3135, 3304-3305 |
| src/pyefis/instruments/leg\_line/\_\_init\_\_.py        |      162 |        6 |       54 |        6 |     94% |81-84, 134-\>137, 152-\>150, 183, 225, 227, 238-\>245 |
| src/pyefis/instruments/leg\_line/wording.py             |      176 |        2 |       50 |        3 |     98% |189, 222-\>224, 240, 304-\>307 |
| src/pyefis/instruments/listbox/\_\_init\_\_.py          |      218 |        0 |       58 |        0 |    100% |           |
| src/pyefis/instruments/live\_binding.py                 |      137 |       34 |       46 |        7 |     75% |80, 104-105, 137, 153-163, 174, 178-179, 191-192, 195, 199-205, 232-233, 255-256, 263, 267-268 |
| src/pyefis/instruments/map/\_\_init\_\_.py              |     1651 |       77 |      468 |       55 |     93% |114, 121-122, 617, 650-\>649, 652, 663, 668-670, 683, 703-704, 718, 777-\>exit, 876, 973, 994-996, 1020-1021, 1022-\>1025, 1033, 1055, 1070, 1102-\>exit, 1114-\>exit, 1164-\>exit, 1216-1217, 1264-1265, 1302-1305, 1492, 1495-1496, 1521, 1526, 1550, 1558, 1568, 1570, 1575, 1612-\>exit, 1614-\>exit, 1635-1636, 1640, 1695-\>exit, 1714-1718, 1721-\>1719, 1732-\>1731, 1756, 1784-\>1786, 1789-1790, 1810, 1835, 1838-1839, 1858-1860, 1869, 1872, 1873-\>1875, 1882, 1883-\>1885, 1955-\>exit, 1974-1975, 1980-1981, 2037-2038, 2040, 2050-\>2068, 2088, 2096-2097, 2128, 2146, 2153-\>2156, 2231, 2506, 2658, 2668 |
| src/pyefis/instruments/map/airspace\_db.py              |      266 |       23 |      108 |       13 |     90% |125, 128, 130, 162, 176, 181, 183-\>178, 211-212, 213-\>208, 246-255, 263-265, 350-351, 352-\>354, 354-\>348, 390, 429-\>423 |
| src/pyefis/instruments/map/chart\_tiles.py              |      296 |       19 |       90 |        7 |     92% |157-158, 185-186, 216-\>214, 236-237, 264-266, 276, 286-289, 309, 312-314, 319-\>323, 325-\>327, 407 |
| src/pyefis/instruments/map/layers/\_\_init\_\_.py       |      454 |       21 |      104 |        9 |     95% |229-230, 308, 425-\>exit, 472, 480, 483, 562, 572, 574, 653-\>exit, 658, 662, 676, 679, 683-\>exit, 690-695, 697, 735, 748 |
| src/pyefis/instruments/map/layers/airports.py           |      279 |       13 |       94 |       13 |     93% |130-133, 143, 145, 164-\>187, 166-\>170, 173-\>179, 184, 236, 275, 302, 318, 367, 412 |
| src/pyefis/instruments/map/layers/airspace.py           |      269 |        5 |       70 |        8 |     96% |198, 224, 251, 262-\>260, 292-\>285, 299-\>295, 315, 319 |
| src/pyefis/instruments/map/layers/charts.py             |       96 |        1 |       18 |        1 |     98% |       181 |
| src/pyefis/instruments/map/layers/flight\_category.py   |      184 |        4 |       52 |        2 |     97% |152-153, 186-\>188, 198-199 |
| src/pyefis/instruments/map/layers/flight\_plan.py       |      767 |       59 |      264 |       29 |     91% |200-201, 207-208, 350, 420, 454-455, 466-\>468, 505, 546-547, 566, 824-\>839, 827-828, 834-835, 862-\>874, 867-870, 903, 910, 915, 919, 932-933, 964, 986, 1007-1011, 1016-1019, 1023, 1029-1034, 1042, 1059, 1070, 1173-\>1176, 1199, 1202, 1204, 1226, 1252-1259, 1271-1272 |
| src/pyefis/instruments/map/layers/glide.py              |      193 |        4 |       46 |        4 |     97% |131, 150-151, 215, 242-\>241, 248-\>exit |
| src/pyefis/instruments/map/layers/navaids.py            |      253 |        1 |       58 |        2 |     99% |85, 234-\>232 |
| src/pyefis/instruments/map/layers/nexrad.py             |      374 |       16 |      100 |       15 |     93% |120, 134, 168, 189-190, 192, 311-\>313, 349-350, 383-385, 391-\>393, 401, 412-\>414, 429, 433, 481-\>483, 505-\>exit, 509, 556 |
| src/pyefis/instruments/map/layers/rivers.py             |       20 |        0 |        0 |        0 |    100% |           |
| src/pyefis/instruments/map/layers/roads.py              |      254 |       17 |       70 |        8 |     92% |96, 153, 235-240, 296-299, 310, 315, 332, 366, 411 |
| src/pyefis/instruments/map/layers/terrain.py            |      383 |       21 |       88 |       12 |     93% |54, 169-171, 188-190, 478, 489, 494-\>497, 498-\>471, 500-504, 505-\>513, 573, 587, 601-\>604, 606-\>561, 608-610, 629-630, 632, 739-\>744 |
| src/pyefis/instruments/map/layers/traffic.py            |      236 |       17 |       68 |        8 |     91% |111, 124-\>exit, 131-\>exit, 139, 162, 197-\>exit, 218, 340-352 |
| src/pyefis/instruments/map/nd.py                        |      455 |       14 |      118 |        4 |     97% |173-\>179, 175-\>178, 287-288, 352-353, 368-\>379, 377-378, 381-\>384, 441-442, 451-452, 468-469, 501-502 |
| src/pyefis/instruments/map/perf.py                      |      147 |        3 |       24 |        3 |     96% |61, 174, 181-\>exit, 259 |
| src/pyefis/instruments/map/raster.py                    |       64 |        0 |       14 |        0 |    100% |           |
| src/pyefis/instruments/misc/\_\_init\_\_.py             |      275 |       58 |       54 |        5 |     77% |173-179, 190-211, 226-227, 248-275, 284-\>exit, 319-320, 375-\>377 |
| src/pyefis/instruments/nav\_status/\_\_init\_\_.py      |      245 |        4 |       90 |        8 |     96% |245, 289, 336-\>338, 338-\>340, 340-\>345, 345-\>347, 347-\>349, 361-\>360, 408-409 |
| src/pyefis/instruments/pa/\_\_init\_\_.py               |       63 |        0 |        6 |        0 |    100% |           |
| src/pyefis/instruments/radio/\_\_init\_\_.py            |      663 |       33 |      140 |       13 |     94% |185-188, 213-214, 244, 266-267, 289, 292-293, 330, 346, 357-\>exit, 560, 588-\>592, 600-601, 623, 659, 662, 806-807, 843-844, 858-859, 864-865, 873, 878-879, 986, 1025, 1031 |
| src/pyefis/instruments/radio/xpdr.py                    |      600 |       30 |      166 |       18 |     94% |202, 318-319, 336, 362-363, 403, 406-407, 417-418, 451-452, 464, 515-\>517, 534-\>538, 536-\>538, 549-550, 564-\>exit, 662-\>664, 693-696, 720, 820, 825, 833-834, 847, 858, 867-\>871, 905, 910, 913 |
| src/pyefis/instruments/tab\_section/\_\_init\_\_.py     |      151 |        7 |       46 |        5 |     93% |99-\>104, 131, 150, 189-\>188, 191-193, 287-288 |
| src/pyefis/instruments/tc/\_\_init\_\_.py               |      238 |        0 |       48 |        0 |    100% |           |
| src/pyefis/instruments/tile.py                          |       82 |        0 |       24 |        0 |    100% |           |
| src/pyefis/instruments/touch\_adjust.py                 |      270 |       27 |       72 |       14 |     88% |92, 98-\>exit, 103-\>exit, 110-\>108, 112-113, 134-135, 207-208, 217-218, 222, 238, 267, 286-287, 298, 313, 317-318, 355, 381, 384-386, 399-\>403, 426-427, 429, 432 |
| src/pyefis/instruments/traffic.py                       |      172 |        3 |       52 |        1 |     98% |322, 357-358 |
| src/pyefis/instruments/vsi/\_\_init\_\_.py              |      678 |       21 |      142 |       17 |     95% |263, 266-\>268, 306, 355-356, 368, 375, 401, 425, 458-\>exit, 482, 557-\>559, 711-\>exit, 715, 720-723, 797-\>exit, 825, 919-924 |
| src/pyefis/instruments/weather/\_\_init\_\_.py          |      420 |       32 |      134 |       13 |     91% |96-\>98, 102, 115-\>exit, 121-122, 126-\>exit, 131-133, 136-138, 143-\>149, 161-\>165, 182-185, 219-221, 223, 233-235, 240, 245-246, 271-272, 288, 291-292, 318, 361-\>370, 443, 525-526, 546-547 |
| src/pyefis/instruments/weather/model.py                 |      120 |        3 |       42 |        3 |     96% |106, 218, 221 |
| src/pyefis/instruments/weston/\_\_init\_\_.py           |       61 |        3 |       14 |        0 |     96% |     11-13 |
| src/pyefis/instruments/wind/\_\_init\_\_.py             |      120 |        0 |       16 |        1 |     99% |   87-\>89 |
| src/pyefis/kiosk.py                                     |      246 |       10 |       74 |        7 |     95% |198, 245-\>250, 294, 301, 305, 307, 392, 400-401, 411-412 |
| src/pyefis/logfilter.py                                 |      101 |        2 |       40 |        1 |     98% |148-149, 177-\>176 |
| src/pyefis/main.py                                      |      400 |       26 |      152 |       12 |     92% |122-\>128, 167, 205-206, 227-\>226, 239-240, 253, 261-262, 264-266, 637, 639-653, 669-670, 676-\>684, 689-\>691, 696-\>699, 699-\>706, 707 |
| src/pyefis/pitch\_offset.py                             |      104 |        3 |       20 |        3 |     95% |89-92, 128-\>130, 143-\>146, 185-\>exit |
| src/pyefis/screens/\_\_init\_\_.py                      |        0 |        0 |        0 |        0 |    100% |           |
| src/pyefis/screens/color\_tokens.py                     |       67 |        2 |       34 |        3 |     95% |121, 129-\>122, 139 |
| src/pyefis/screens/instrument\_spec.py                  |      190 |       17 |       94 |       16 |     88% |143, 147, 206, 237, 241, 247, 251, 254, 256, 305, 309, 324, 408, 414, 448, 453, 488 |
| src/pyefis/screens/instrument\_table.py                 |       32 |        1 |        2 |        1 |     94% |       137 |
| src/pyefis/screens/screenbuilder.py                     |      260 |        8 |       86 |        2 |     97% |50-53, 59-60, 233-\>236, 387-388 |
| src/pyefis/screens/screenbuilder\_config.py             |      135 |        0 |       78 |        0 |    100% |           |
| src/pyefis/screens/screenbuilder\_cylinders.py          |      134 |       10 |       46 |       11 |     88% |69-\>79, 74-77, 85, 92-\>94, 99-\>103, 117, 131-\>137, 133-\>135, 182-183, 189, 207, 231, 240-\>exit |
| src/pyefis/screens/screenbuilder\_display.py            |       31 |        0 |       14 |        0 |    100% |           |
| src/pyefis/screens/screenbuilder\_encoder.py            |      342 |       33 |      164 |       14 |     91% |53, 157-\>exit, 162-\>exit, 207-209, 275-\>exit, 288-289, 294-295, 301, 314-315, 346-347, 359-\>exit, 403, 418-419, 444-446, 448, 455-456, 467-470, 479, 487-488, 498, 507, 520-521 |
| src/pyefis/screens/screenbuilder\_factory.py            |      248 |        8 |       52 |        9 |     94% |94, 133-134, 203, 205, 215, 216-\>218, 219, 229-\>231, 232, 3847-\>3849 |
| src/pyefis/screens/screenbuilder\_layout.py             |      130 |        0 |       70 |        0 |    100% |           |
| src/pyefis/screens/screenbuilder\_options.py            |      148 |        9 |       58 |        1 |     95% |61, 68-69, 115-116, 197-198, 215-216 |
| src/pyefis/screens/screenbuilder\_overlay.py            |       46 |        0 |       10 |        0 |    100% |           |
| src/pyefis/screens/screenbuilder\_preferences.py        |       65 |        3 |       34 |        0 |     97% |     54-56 |
| src/pyefis/startup\_notice.py                           |      129 |        2 |       24 |        2 |     97% |  179, 235 |
| src/pyefis/system\_menu.py                              |      505 |       30 |      132 |       17 |     93% |167-\>exit, 218-219, 226-\>exit, 229-\>exit, 236, 248-249, 260, 338-\>336, 344, 354, 360, 392-393, 438-\>432, 442-\>440, 559-562, 582-\>584, 656, 693-696, 701-\>703, 711-712, 747-749, 754-\>756, 760-761, 769-771, 778-779 |
| src/pyefis/version.py                                   |        2 |        0 |        0 |        0 |    100% |           |
| src/pyefis/weather\_client.py                           |      188 |        4 |       46 |        2 |     97% |184-185, 237, 343 |
| **TOTAL**                                               | **44703** | **3082** | **13328** | **1336** | **92%** |           |


## Setup coverage badge

Below are examples of the badges you can use in your main branch `README` file.

### Direct image

[![Coverage badge](https://raw.githubusercontent.com/billmallard/pyEfis/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/billmallard/pyEfis/blob/python-coverage-comment-action-data/htmlcov/index.html)

This is the one to use if your repository is private or if you don't want to customize anything.

### [Shields.io](https://shields.io) Json Endpoint

[![Coverage badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/billmallard/pyEfis/python-coverage-comment-action-data/endpoint.json)](https://htmlpreview.github.io/?https://github.com/billmallard/pyEfis/blob/python-coverage-comment-action-data/htmlcov/index.html)

Using this one will allow you to [customize](https://shields.io/endpoint) the look of your badge.
It won't work with private repositories. It won't be refreshed more than once per five minutes.

### [Shields.io](https://shields.io) Dynamic Badge

[![Coverage badge](https://img.shields.io/badge/dynamic/json?color=brightgreen&label=coverage&query=%24.message&url=https%3A%2F%2Fraw.githubusercontent.com%2Fbillmallard%2FpyEfis%2Fpython-coverage-comment-action-data%2Fendpoint.json)](https://htmlpreview.github.io/?https://github.com/billmallard/pyEfis/blob/python-coverage-comment-action-data/htmlcov/index.html)

This one will always be the same color. It won't work for private repos. I'm not even sure why we included it.

## What is that?

This branch is part of the
[python-coverage-comment-action](https://github.com/marketplace/actions/python-coverage-comment)
GitHub Action. All the files in this branch are automatically generated and may be
overwritten at any moment.