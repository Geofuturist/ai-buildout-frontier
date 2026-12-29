# Methodology

**Datasets:** abf-layers, United States, version {version_layers} (DOI: {DOI_layers}) ·
abf-boundaries, version {version_boundaries} (DOI: {DOI_boundaries}) · abf-fra, France, version {version:abf-fra} (DOI: {DOI:abf-fra}) · abf-dc, data centers of the world, version {version:abf-dc} (DOI: {DOI:abf-dc}) · abf-energy, power plants of the world, version {version:abf-energy} (DOI: {DOI:abf-energy}) · abf-energync, solar plants of the world (non-commercial), version {version:abf-energync} (DOI: {DOI:abf-energync}) · abf-index, territory index of the world point layers, version {version:abf-index} (DOI: {DOI:abf-index}) · abf-dcpower, statements on data-center power, version {version:abf-dcpower} (DOI: {DOI:abf-dcpower}). Each dataset has its own DOI and is cited on its own.

## What this site is

AI Buildout Frontier is an open observatory of data layers on the physical side of AI. It covers the
power system of the United States by county: what generates electricity, how much is consumed,
where transmission lines run, and what is waiting to connect to the grid. For France it covers
generation, consumption and transmission lines by department, and the data centers that can be
found in the national register of classified installations. For the world it shows data centers as two sources list them: the
Atlas of Data Center Politics and Epoch AI. Further countries and layers follow.

The project started from a research question: which of the indicators that AI governance relies
on can actually be collected from open data and checked by someone else? The map is how we work
on that question. Every layer on it can be downloaded, cited and rebuilt from its source.

## How to read a layer

**A layer is named after its source, not after what it might stand for.** “Generation · EIA-860 ·
county” tells you what EIA-860 lists for a county. It does not tell you how much power that county
can supply. We keep the two apart because a layer states a fact. An estimate would need its own
assumptions, and those belong in a methods text, not in the data.

**Blank is not zero.** We separate three states: there is a value; we looked and found nothing; we
have not looked. A county with 0 MW of generation is a statement that EIA-860 lists no operating
generator there. A county marked “Not covered” in the legend is not covered by the layer. Sometimes
a covered county has an empty field because the value does not exist, for example the highest
voltage in a county with no line. The pop-up then says why.

**Each layer keeps its source's license.** The project has no single data license. Our own code is
under the MIT license, and our own compilations, such as the boundary set, are under CC BY 4.0. If
you combine layers, join them by unit code (`unit_id` or `fips`). The combined file carries the
obligations of every license in it.

**Every layer shows its dates**: the period the source covers and the day we built the layer. The
map shows them too, because the sources update on different schedules, from yearly to never again.

**Every layer states how it was checked.** All energy layers are published as the source gives
them (`source_as_is`). Our scripts place, sum or measure the source's own records and run the
automated checks listed below. No value in them was re-checked by a person or by an AI agent. A
layer that rests on judgment, such as deciding which registry entry is a data center, states how
much of that judgment was re-checked and by whom: in the French data-center layer, every record was
re-checked by an independent AI agent. In the world data-center layers, places are set by rules and a random sample of them was checked by an independent AI agent.

## United States · abf-layers

| Layer | Source | Value per state and county | Data through | License |
|---|---|---|---|---|
| Generation | Form EIA-860, U.S. Energy Information Administration | net summer capacity of operating generators, MW; number of generators; number of plants | {current_through:energy_generation_eia860_adm2} | U.S. Government work |
| Demand | OEDI submission 8562, National Laboratory of the Rockies | highest hourly electricity demand in the year, MW (modeled) | {current_through:energy_demand_nrel8562_adm2} | CC BY 4.0 |
| Transmission lines | HIFLD national transmission-line file, archived copy | km of line inside the county by voltage class; highest voltage present. The line segments are a separate layer | {current_through:energy_transmission_hifld_adm2} | Public domain (publisher statement in HIFLD metadata; produced by ORNL for DOE) |
| Interconnection queue | Queued Up, Lawrence Berkeley National Laboratory and GridTracker | MW and number of active requests to connect to the grid | {current_through:energy_queue_lbnl_adm2} | CC BY 4.0 |

Every county layer lists all 3,144 counties and county-equivalents of the United States, and every state layer lists
the 50 states and the District of Columbia. Values cover the 48 contiguous states and the District of Columbia:
3,109 counties and 49 states. Alaska and Hawaii are listed but marked not covered, because they need their own map
projection. In the county queue layer the nine Connecticut planning regions are not covered either (see below).

A state value is computed from the records that name the state, not by adding up its counties. So a state can differ
from the sum of its counties: an offshore plant belongs to a state but to no county, and a record can name one state
while its coordinates or county code lie in another. The file state_reconciliation.csv, published with the layers,
explains every such difference.

### Generation · EIA-860 · county

- **Edition.** Form EIA-860, {edition:energy_generation_eia860_adm2} · data through
  {current_through:energy_generation_eia860_adm2}. EIA publishes a new edition every year.
- **What is counted.** Only generators with status “OP”, operating. Generators on standby or
  temporarily out of service are left out. The value is net summer capacity as reported to EIA. We
  count both generators and plants, because one plant often has many generators.
- **How plants are placed in counties.** By their coordinates: first a plain point-in-polygon test.
  A few plants on the shore fall just outside every county, because the Census cartographic
  boundaries are trimmed to the coastline. For those we take the nearest county within 1 km. When
  we first built the layer, on the 2024 edition, we checked this rule against EIA's own county
  field for the 8 plants it affected, and all 8 matched. Three offshore wind plants, Block Island,
  South Fork Wind and the Coastal Virginia Offshore Wind pilot, lie farther out. Together they have
  171.3 MW and are not assigned to any county.
- **What it does not show.** Form EIA-860 covers power plants with a combined nameplate capacity of
  1 MW or more. Emergency and standby generators at data centers and other buildings are generally
  not reported to it. Generators that entered service after
  {current_through:energy_generation_eia860_adm2} are not in this edition.

### Generation · EIA-860 · state

- **What is counted.** The same operating generators as in the county layer, summed by the state named in each
  generator's record. Coordinates are not used.
- **Why a state can differ from its counties.** The three offshore wind plants (171.3 MW) are in their states but in
  no county. And 22 plants (5,272.8 MW) are recorded in one state while their coordinates fall in a county of
  another. For example, John Day, The Dalles and McNary are recorded in Oregon but placed in Washington counties, and
  Hoover Dam (AZ) is recorded in Arizona and placed in a Nevada county. We keep the state of the record and do not
  judge which field is right.

### Demand · NREL OEDI 8562 · county

- **Edition.** OEDI submission 8562, {edition:energy_demand_nrel8562_adm2} · data through
  {current_through:energy_demand_nrel8562_adm2}. The dataset is static: a later year would need a
  new submission.
- **What the value is.** For each county, the highest hourly electricity demand in 2023, in MW.
  2023 is the last year of the dataset's 2016–2023 series.
- **How the dataset is modeled.** Utilities do not meter or publish demand by county, so the
  dataset estimates it. Retail electricity sales reported by utilities are totaled by state and
  allocated to counties by each county's share of the state population. The hourly shape comes from
  the reported demand of the surrounding balancing-authority regions. Power plants' reported direct
  use and estimated self-consumption of rooftop solar are added separately.
- **What it does not show.** Measured demand at any place. Because sales are spread by population,
  a large load that does not follow population, such as a data center campus in a county with few
  residents, is spread across its state rather than placed in its county.
- **Attribution.** Kodi Obika, Wesley Cole and Marie Rivers, National Laboratory of the Rockies
  (NLR), DOI 10.25984/3366592. The laboratory was called the National Renewable Energy Laboratory
  (NREL) until December 2025; the layer keeps the name NREL, under which the dataset was announced.

### Demand · NREL OEDI 8562 · state

- **What the value is.** The highest hourly demand of the state in 2023. We add up the hourly profiles of the state's
  counties for each of the 8,760 hours and take the highest total. Adding up the county peaks would overstate it,
  because counties peak at different hours: over the 49 states the sum of county peaks is 1.5% higher.
- **Why the state level fits this dataset.** The dataset starts from utility sales totaled by state and spreads them
  over counties by population. The state value does not depend on that split as much as a county value does.

### Transmission lines · HIFLD · county

- **Edition.** {edition:energy_transmission_hifld_adm2} · data through
  {current_through:energy_transmission_hifld_adm2}. The source is no longer updated.
- **What the values are.** Kilometers of line inside the county by voltage class, their total, the
  highest voltage present, whether the county has any line at all, and what share of its line
  length has no recorded voltage. The classes are 69, 115, 138, 230, 345 and 500 kV, 735 kV and
  above, and one class for lines below 69 kV or without a recorded voltage.
- **Inside, not across.** We measure line length inside each county. We do not count lines crossing
  a county boundary, because a boundary shifted by a kilometer can flip that count while the length
  inside barely changes. The kilometer columns are rounded to whole kilometers, so their total can
  differ from the true length by up to 4 km.
- **Empty values.** Twelve county-equivalents have no HIFLD line inside them: four independent
  cities in Virginia, the islands of Nantucket and Martha's Vineyard, and six rural counties. In
  two more, Hamilton County, Iowa, and Clare County, Michigan, the line inside is shorter than
  0.5 km, so the total rounds to 0 km while “has any line” says yes. Where a county has lines but
  none with a recorded voltage, the highest voltage is left blank.
- **Where the data comes from.** HIFLD Open, the public portal that distributed this file, was
  discontinued by the U.S. Department of Homeland Security on 26 August 2025; the announcement gave
  no reason. We use an archived copy of the national file: the copy is dated 26 February 2026, and
  its newest record is from 26 September 2024. Other public archives of the file exist, for example
  on DataLumos (DOI 10.3886/E240591V1). Which archive our copy came from was not recorded, and we
  have not matched it to those archives record by record. So we publish our copy itself next to
  the layer, and anyone can check our processing against it.
- **License.** Public domain (publisher statement in HIFLD metadata; produced by ORNL for DOE). Our
  archive carries no dataset metadata of its own, so the statement is taken from a copy of the
  publisher's metadata for the same edition, kept by the Penn State Data Commons. The lines were
  produced by Oak Ridge National Laboratory, which a contractor runs for the Department of Energy.
  That is why we rely on the publisher's statement and not on the rule for works of federal
  employees.
- **Was the geometry withdrawn?** Before we publish the location of infrastructure, we check
  whether its publisher withdrew it for security reasons (see “What we do not publish”). HIFLD did
  not: no reason was given for closing the portal, and the U.S. Energy Atlas of EIA still offers
  the transmission-line file as an archived layer.
- **What it does not show.** How much power can flow into a county. An earlier version of this
  project estimated that from line ratings, and we dropped the estimate (see “Why there is no
  index”).

### Transmission lines · HIFLD · segments

- **What it is.** The 93,880 line segments of the same archived file inside the contiguous United
  States. Each keeps its HIFLD ID, voltage, voltage class, owner and status (in service or not
  available).
- **Voltage band.** Each segment also gets a band shared by all transmission layers of the project:
  below 100 kV, 100–199, 200–299, 300–399, 400–599, 600 kV and above, direct current, unknown. The
  band is computed from the recorded voltage; the class is used only when no number is recorded. A
  segment without a usable voltage is in the band “unknown”. The direct-current band is empty in
  this release, because no segment in the file is marked as direct current.
- Edition, license and provenance are the same as for the county layer above.

### Transmission lines · HIFLD · state

- **What the values are.** The same measures as for counties, for the whole state: kilometers inside the state by
  voltage class, their total, the highest voltage, and the share without a recorded voltage.
- **How.** We add up the lengths inside the state's counties before rounding and round once, so a state can differ
  from the sum of its rounded counties by a few kilometers. Lines over water beyond the Census coastline are in no
  county and so in no state.
- Edition, license and provenance are the same as for the county layer.

### Interconnection queue · LBNL Queued Up · county

- **Edition.** {edition:energy_queue_lbnl_adm2} data file · data through
  {current_through:energy_queue_lbnl_adm2}. A new edition appears every year.
- **What the value is.** Megawatts and number of projects with an active request to connect to the
  grid, by the county where the project would be built. All grid operator regions are included.
  When a request has more than one capacity value in the file, we take the largest, not the sum.
- **What is left out.** Requests with a capacity of zero or less; requests outside the contiguous
  states or with no state given; requests without a county code; and requests in Connecticut. The
  source codes Connecticut projects by the state's former counties, which do not map onto the
  planning regions the Census has used since 2022. So the nine regions are marked not covered
  rather than shown as zero. The layer's known gaps list each excluded group with its count and
  megawatts. Together, the groups account exactly for the difference between the layer and the
  source file.
- **What it does not show.** These are power plants and batteries asking to connect, not
  electricity users. Most requests are never built. There is no public county-level queue of new
  large loads such as data centers: utilities and grid operators collect that information, but in
  the cases we checked they keep it confidential.
- **Attribution.** “Lawrence Berkeley National Laboratory and GridTracker”, as the license asks.
  This is the jointly released data file under CC BY 4.0. It is not the GridTracker website, whose
  terms do not allow reuse.

### Interconnection queue · LBNL Queued Up · state

- **What is counted.** The same active requests as in the county layer, summed by the state named in each request.
- **What the state level adds.** Connecticut, which the county layer cannot cover, and 35 requests that give a state
  but no county code. Five requests name one state and carry the county code of another; each counts in the state it
  names and in the county of its code.
- **What is left out.** Requests with a capacity of zero or less, and 53 requests with no state or the code MX. The
  layer's known gaps list each group with its count and megawatts.

## France · abf-fra

The French layers form a separate dataset, abf-fra, with its own DOI. They cover the 101
departments: the 96 of metropolitan France, Corsica included, and the five overseas departments.
Values are attached to a department by the department code given in each source, not by
geometry. The exception is transmission lines, whose length is measured inside each department.
Department outlines come from Natural Earth 1:10m (see "Administrative boundaries"), so they are
generalized. Department names follow the official geographic code of INSEE: where Natural Earth
spells a name differently, the INSEE spelling is used.

From version 0.2.0, the three energy layers are also published for the 18 regions. Their sections
follow the data-center layer below.

| Layer | Source | Value per department | Data as of | License |
|---|---|---|---|---|
| Generation | National register of production and storage installations, via ODRÉ | maximum installed capacity of operating installations, MW, by technology group; storage separately | 31 July 2026 | Licence Ouverte / Open Licence 2.0 |
| Electricity consumption | Agence ORE | electricity delivered in the year, MWh, by sector; number of delivery points | year 2024 | Licence Ouverte / Open Licence 1.0 (departments), 2.0 (regions) |
| Transmission lines | RTE line data, in a copy republished by DDTM de l'Eure | km of line in operation inside the department by voltage band | 30 June 2023 | Licence Ouverte / Open Licence 2.0 |
| Data centers | Register of classified installations (ICPE), Géorisques | points: data centers present in the register | extract of 10 October 2026 | Licence Ouverte / Open Licence 2.0 |

French and U.S. values measure different things: maximum installed capacity rather than net summer
capacity, delivered energy over a year rather than a modeled peak hour. Compare them only with that
in mind.

### Generation · ODRÉ national register · department

- **Edition.** Registre national des installations de production et de stockage d'électricité,
  snapshot of 31 July 2026, published on Open Data Réseaux Énergies (ODRÉ) and updated monthly. RTE
  compiles the register from its own data and the data of the distribution network operators:
  Enedis, EDF SEI and local distribution companies.
- **What is counted.** The maximum installed capacity (puissance maximale installée) of the
  installations in operation on the snapshot date. An installation counts unless it has a
  disconnection date, was commissioned after the snapshot date, or is marked as temporarily
  withdrawn. Installations without a commissioning date are counted, because the register lists
  them. Installations under 36 kW are aggregated in the register and included.
- **Groups and storage.** Technology groups follow the register: nuclear, fossil (non-renewable
  thermal), hydro, wind, solar, bioenergy and other. Pumped-storage hydro stays in hydro, as the
  register classifies it. Other storage, mostly batteries, is a separate column and is not part of
  the total.
- **What is left out.** Aggregated rows without a department code (34.1 MW), and installations in
  Saint-Pierre-et-Miquelon, Saint-Barthélemy and Saint-Martin (135.1 MW), which are not
  departments. With them, the department values add up exactly to the register total.
- **Closed plants.** If a plant on our list of known closures appears as operating, the build stops
  and the case is decided from public sources. The list and every decision are in the code
  repository.

### Electricity consumption · Agence ORE · department

- **Edition.** "Consommation annuelle d'électricité et gaz par département", Agence ORE, year 2024.
  Only electricity is used.
- **What the value is.** Electricity delivered to consumers in the department during the year, in
  MWh, as reported by the grid operators: in total and by sector (residential, tertiary, industry,
  agriculture, unknown), with the number of delivery points. Consumers connected directly to the
  transmission network are included.
- **Not peak power.** This is metered energy over a year. It is not comparable with the modeled peak
  hour of the U.S. demand layer.
- **Rows without a value.** In 31 departments the source publishes 85 department × sector rows
  without a value. Totals there are lower bounds; the field `n_rows_without_value` marks them.
- **Confidentiality.** The source hides small values at municipal level. We compared the department
  file with the sum of the municipal file of the same source: department totals are 0.12% higher
  nationally, so they are not reduced by this confidentiality.

### Transmission lines · RTE · department

- **Edition.** RTE's datasets of overhead and underground lines, data as of 30 June 2023, in the
  copy republished by the Direction départementale des territoires et de la mer de l'Eure on
  data.gouv.fr.
- **Why a 2023 copy, and why no segments.** RTE's current list of lines on ODRÉ (edition of 16 June
  2026) has no coordinates. Its description says: "RTE a fait évoluer l'accès aux données GPS des
  infrastructures du réseau public de transport pour des raisons de sécurité publique" (RTE has
  changed access to the GPS data of the transmission network for reasons of public security;
  https://odre.opendatasoft.com/explore/dataset/lignes-aeriennes-rte-nv/). We do not republish locations that their operator withdrew for security (see "What we
  do not publish"), even when an older copy and its license would allow it. So the line segments
  are not published. Kilometers per department are: they do not show where a line runs.
- **What the values are.** The same method as the U.S. county layer: length of line inside the
  department, by the voltage bands shared by all transmission layers of the project. Direct-current
  lines have their own column. Lines recorded as de-energized (hors tension) are counted without a
  voltage. Only lines in operation are counted; lines with an administrative approval that are not
  yet built are left out.
- **Coverage.** 94 departments of continental France. Corsica and the overseas departments have
  grids separate from the RTE network and are marked not covered.
- **Outlines.** Department outlines are Natural Earth 1:10m, so a line within about a kilometer of
  a department boundary may be counted in the neighboring department. 793.5 km of line lie outside
  the 94 departments (coast and international connections) and are not counted.
- **What it does not show.** How much power can flow into a department.

### Data centers · classified installations (ICPE), Géorisques · points

- **The register.** France registers installations whose activities exceed environmental
  thresholds as installations classified for environmental protection (ICPE). Géorisques publishes
  the register. A data center appears in it when its installations cross these thresholds. Being
  in the register is a fact about the register: it says nothing about the size of the site, and
  data centers below the thresholds are not in it at all.
- **Finding data centers in it.** The register has no category for data centers, and its activity
  codes are two-digit divisions only. We select records by three rules: the name contains a
  data-center term; the operator is on our list of data-center operators (for operators with other
  lines of business, only when the name also points to a data center); or the site is named as a
  data center in a public document of its operator. The rules and lists are in the code
  repository. Each point records which rule found it.
- **Checking.** An independent AI agent, working from a written protocol and not involved in
  writing the rules, checked each selected record against its register card and a public source.
  The agent can confirm or dispute a record; it cannot add one. Of 46 selected records, 43 were
  confirmed and are published; 3 could not be confirmed and are left out. The agent's verdicts are
  published with the dataset (icpe_agent_verdicts.csv).
- **Misses.** The agent also checked random samples of records the rules left out. They contained
  data centers, and the rules were extended to include them. From the last sample we estimate that
  roughly 3 to 72 of the 177 left-out records that were never checked may be data centers. The
  layer is therefore a lower bound of the data centers in the register.
- **Location.** The register gives coordinates but not their precision, so every point is shown at
  commune precision. We do not use geocoders.
- **What is not published.** Classification headings (rubriques), the regime of the installation,
  its equipment and the contents of inspections are never collected into the layer.

### Generation · ODRÉ national register · region

The same register, snapshot and rules as the department layer. The difference is how an
installation is placed: by the region code in the register, not by summing departments. Some
aggregated rows of small installations have a region code but no department code (36 rows,
28.9 MW). They are in a region but in no department, so a region total can be larger than the sum of
its departments. Thirteen such rows have no region code either (5.2 MW) and are left out, as are
Saint-Pierre-et-Miquelon, Saint-Barthélemy and Saint-Martin.

### Electricity consumption · Agence ORE · region

Taken from Agence ORE's dataset by region for 2024, not summed from departments. Following our rule
of using a source at its own resolution, we prefer the source's own regional figures. The datasets
by region and by department are separate extracts: nationally the regions are 0.10% higher than the
sum of the departments, and no region differs by more than 1%. The source does not explain the
difference. Unlike the department dataset, the regional one has no rows without a value. Everything
else is as in the department layer: delivered energy over a year, not peak power.

### Transmission lines · RTE · region

The same line data, method and rules as the department layer. Regions are merged from the same
department outlines, so region totals equal the sums of their departments. Corsica and the five
overseas regions are not covered.

## World · abf-dc

The data-center layers of the world form a separate dataset, abf-dc, with its own DOI. Version 0.2.0 has five layers from two sources: the three layers of version 0.1.0, unchanged, and two that count the Atlas
records by place and by U.S. county. Each source keeps its own layer: the two count different things, and whether a site
of one is in the other is itself a finding, recorded site by site.

| Layer | Source | What it holds | Data as of | License |
|---|---|---|---|---|
| Data centers · records | Atlas of Data Center Politics, Infrastructure Lab, National University of Singapore | 9,865 data-center records in 126 countries and territories, placed at towns or U.S. counties | Atlas data of 8 October 2026 | CC BY 4.0 |
| AI data centers · sites | Epoch AI, AI data centers | 94 of the largest AI data-center sites, with current IT power | file of 12 October 2026 | CC BY 4.0 |
| Data centers · records by country | Atlas of Data Center Politics | Atlas records in each of the 242 countries and territories, by status and size class | Atlas data of 8 October 2026 | CC BY 4.0 |
| Data centers · places | Atlas of Data Center Politics | Atlas records with a town point, counted at 2,303 places | Atlas data of 8 October 2026 | CC BY 4.0 |
| Data centers · county | Atlas of Data Center Politics | Atlas records of the United States, counted by the county each record names, for 3,144 counties | Atlas data of 8 October 2026 | CC BY 4.0 |

### Data centers · Atlas of Data Center Politics · records

- **The source.** The Atlas collects data centers, policies and events from public sources and gives the sources of
  each record. It has no bulk download yet, but each country's table can be copied from the site. We copied the tables
  of all 126 countries and territories in its national list between 14 and 18 October 2026, by hand, as the Atlas asks
  automated clients to stay off its data. The copies are published with the dataset.
- **Records, not facilities.** We keep every row. 329 rows are identical in every field to another row, and 1,222
  share name, address and operator with another. They may be separate buildings or phases that the table does not tell
  apart, so we do not merge them; the groups are marked in the data.
- **Status and size.** As the Atlas gives them. Its status Operating / Construction covers both operating sites and
  sites under construction. Size is one of four classes, from Small (below 10 MW) to Gigascale (above 999 MW). The
  Atlas does not say whether a class means IT power or the power of the whole facility, so we do not convert classes to
  megawatts. Where the Atlas says Unknown, so do we.
- **Identifiers.** The Atlas table has no record identifiers. Ours are computed from the content of each row, so a
  record that the Atlas edits gets a new identifier in our next version.

#### How records are placed

The Atlas keeps a point for each record, but its table copies do not include it. We place each record ourselves, by a
fixed chain; the first step that works gives the place:

1. a town named in the record's address, found in GeoNames within the record's country and region;
2. in the United States, a place named in the address and found in the Census Gazetteer 2023;
3. a town named in the record name, by its main GeoNames name only. It must lie in the record's region and, if the
   record has an address, appear in it; in the United States it must lie in the county the record gives. A name that is
   also the name of a region counts only if the town is the seat of a first-level region or the national capital;
4. in the United States, the county the record gives. The record is placed in the county, without a point;
5. otherwise no place below the country.

GeoNames lists towns of more than 500 people and the seats of administrative units. When several towns of the same name
lie in one region and only one has people, that one is taken. We use no geocoding service and no approximate matching of
names. A point marks the town, not the site, which can lie kilometers away.

Result: 61.7% of Atlas records have a town point (44.2% from the address, 0.4% from a Census place, 17.1% from the
name), 16.0% are placed in a U.S. county, and 22.3% have no place below the country. Outside the United States the last
share is 37.1%: many Atlas records there have no address.

Because a point marks the town, many records share one point: the 6,087 records with a point lie at 2,303 places, and 109
places hold 10 or more records each (Shanghai 80, Beijing 70, Ashburn 57). The map therefore shows the Atlas by place. A
place with one record is drawn by that record's size class, a place with more records shows their number, and clicking it
lists them. We do not spread the records around the town, because each spread point would be a position that no source
gives. A fan that opens on a click lays out up to 30 records on the screen around the town point; it is a diagram, not a
map of sites, and it is not saved or shared.

**How good is a town taken from the name?** We tested the rule on 4,160 Atlas records whose town is known from their
address, applying it as it applies to records without an address. It gave a town for 2,230 of them: the same town in
86.9%, a different town less than 25 km away in 8.3%, and 25 km or more away in 4.9%. In the United States the shares
are 93.2%, 5.5% and 1.3%; elsewhere 82.8%, 10.0% and 7.2%. Most records placed this way have no address, and their names
may point to a region or market more often than the names of the test records, so the true accuracy may be lower.

Epoch AI sites are placed by the same chain, without the county step, since the Epoch AI file gives no county, and
without the town from the name for U.S. sites.

### AI data centers · Epoch AI · sites

- **The source.** Epoch AI tracks the largest AI data centers, chosen mostly by computing capacity, with a lower bar
  outside the United States and mostly sites that become operational in 2024 or later. 77 of its 94 sites are in the
  United States. Epoch AI estimates that its database covers 44% of the world's deployed AI computing capacity (as of
  14 October 2026, 90% interval 23–81%). It is not a census of data centers.
- **Power.** Current IT power in MW, as Epoch AI estimates it: the power available to servers, network and storage,
  without cooling. Epoch AI notes that total facility power is 20–50% higher. A site with 0 MW is one where Epoch AI
  counts no IT power in operation yet; it is a value, not a gap.
- **Other values.** Compute in H100 equivalents, capital cost and chip types are Epoch AI's estimates. Owners, users and
  projects keep Epoch AI's confidence tags (confident, likely, speculative).

#### Is an Epoch AI site in the Atlas?

For each Epoch AI site, the file checks.csv records whether the Atlas lists the same site. If an Atlas record has the
same street address (in the United States the same house number, street and state), the script marks it found. If not,
the script lists candidates, Atlas records in the same town or U.S. county that share a word of the owner, name or
project, and V judged them. Without candidates the cell stays not checked. Of the 94 sites, 63 are found in the Atlas
(30 by address, 33 by V), 2 are not found, and 29 are not checked. Not checked does not mean absent: an Atlas record
without an address cannot be matched by address.

### Data centers · Atlas of Data Center Politics · records by country

The number of Atlas records in each country and territory, by status and size class, counted by the country the Atlas
gives, not by the point. 116 countries and territories have 0: the Atlas lists none for them. That is a statement about
the Atlas. The Atlas itself warns that absence from it is not evidence that a facility does not exist.

#### Borders and disputed areas

Countries come from abf-boundaries v0.2.0. One Atlas record lies in Simferopol, in Crimea, which that release shows under
Russian control and records as claimed by Ukraine. The record carries both the country the Atlas gives and the state in
control. The one record that the Atlas lists under Somaliland is counted under Somalia, because the boundary frame has no
separate unit for it. Neither choice is a position of the project.

#### How the places were checked

An independent AI session, which did not build the layers, checked a fixed random sample of places against GeoNames and
the Census files: 10% of each place source, plus separate samples of the riskier rules. Of 870 checks, 845 agreed, 17
were disputed and 8 could not be decided; all 156 county placements agreed. The disputed places came from errors in the
rules, such as reading the Malaysian state Johor as the city of Johor Bahru, so we corrected the rules rather than single
points, and rebuilt the layers. Three places the corrected rules still gave were removed. The corrected rules gave 82
records another or a new town; a second AI session read all 82 against each record's address, name and region, and all
agree. The same session checked 13 cells of checks.csv against public web pages: 9 confirmed, 2 disputed and settled by
the address rule, 2 undecided.

### Data centers · Atlas of Data Center Politics · places

The Atlas records with a town point, counted by place: one row for each of the 2,303 towns and U.S. Census places, with
the number of records by status and size class. A place is a town, not a site, and the records of one place may be
separate sites, buildings or phases, or repeats that the table does not tell apart. For a place with one record the row
also gives its size class, so the map can draw it like a single record. 3,778 records have no town point and are not in
this layer: 1,583 U.S. records placed in a county, counted in the county layer, and 2,195 records without a place below the
country.

### Operator types

The Atlas gives each record one of 20 operator types, from Colocation (4,656 records) to Regulator (1). On the map we
group them into six colors and gray: colocation, telecom, developers and investors, cloud, enterprise and IT services,
AI compute, and other or unknown. The exact Atlas type is shown for each record, and the grouping is published with the
dataset. The type describes who runs a site, not what it is used for. The Atlas type AI Compute is therefore not the
same as an Epoch AI site: the 63 Epoch AI sites that we found in the Atlas match 75 Atlas records, and only 10 of them
have the type AI Compute; 39 are Cloud and 24 Colocation. The two layers use different colors, and each can be turned
off. A place with two or more records is drawn as one gray badge with their number, because coloring it by the group that
prevails would be our reading of the mix; the filter by type shows the number of records of one chosen group.

### Data centers · Atlas of Data Center Politics · county

The Atlas records of the United States, counted by the county each record names in its own state and county fields, not by
the point we gave it. Records with and without a point count alike. The county is found by the rule we use to place
records in a county: the exact name within the state, then the name without the word County, Parish or the like. The
independent check of version 0.1.0 confirmed it on 156 of 156 sampled records.

3,914 of the 4,038 U.S. records are counted in 812 counties; Loudoun County, Virginia, has the most (179). 124 records are
counted under no county, and the file county_records.csv says why for each:
- 70 give a name that a county and an independent city of the same state share, such as Fairfax in Virginia (46 records),
  and do not say which they mean. Deciding by our point would not help: a postal address in "Fairfax, VA" puts the point in
  the city, while the site may lie in the county.
- 21 are in Connecticut. The Atlas gives the state's eight historical counties, which the U.S. Census Bureau replaced with
  nine planning regions in 2022, and our boundaries have the planning regions.
- 32 give no county and 1 gives no state.

Where records cannot be assigned, we show the units as not covered rather than 0: the nine Connecticut planning regions and
both units of the Fairfax, Baltimore, St. Louis and Franklin pairs. 0 elsewhere means that no Atlas record names the
county, which is a statement about the Atlas. For 160 of the 2,331 U.S. records that have both a point and a county, the
point lies in another county than the one the record names. This is one reason we count by the record and not by the point.

## World · Power plants

Two datasets from the Global Integrated Power Tracker of Global Energy Monitor (GEM), September 2026 release, a table of 183,404 generating units and phases. The tracker compiles GEM's eight trackers: coal, oil and gas, utility-scale solar, wind, hydropower, nuclear, bioenergy and geothermal power. Each tracker includes plants above its own capacity threshold and has its own date, from February 2026 for solar and wind to September 2026 for bioenergy. Smaller plants and distributed solar below 1 MW are not included, so the totals are not national capacity.

GEM distributes the tracker under CC BY 4.0, but notes that records with a “TZ ID” were partially or fully sourced from TransitionZero's Solar Asset Mapper, which is under CC BY-NC 4.0. We keep the two apart. The 164,672 other units form abf-energy (CC BY 4.0), shown as “Power plants”. The 18,732 TransitionZero units, all utility-scale solar (84,304 MW), form abf-energync (CC BY-NC 4.0, non-commercial use only), shown as “Solar plants”. 15 plants have units in both.

### Power plants · Global Energy Monitor · plants

**What a row is.** A row holds the units of one GEM plant that have the same type and the same status and lie at one point; its capacity is their sum. A plant with units of two statuses has two rows. Units of a plant whose points are more than 1 km apart form separate rows, and each row keeps the point GEM gives for its first unit. We make no new coordinates.

**Status.** We use GEM's eight base statuses: announced, pre-construction, construction, operating, shelved, cancelled, mothballed and retired. GEM also infers two statuses from lack of observed progress, shelved after two years and cancelled after four; we count them under shelved and cancelled and keep GEM's exact status in the files. The map shows operating plants by default, and other statuses can be added. Each status has its own symbol: filled for operating, pale for mothballed or retired, hatched for construction, an outline for announced or pre-construction, an outline with a question mark for shelved and with a cross for cancelled.

**Country.** GEM's country names do not always follow political boundaries, as GEM itself notes. We give the country twice. The first comes from the country table in GEM's own file, mapped to our boundary frame; six territories that GEM lists separately are part of France or the Netherlands in the frame. The second is the country of the frame in which the point lies, or, for a point just off the generalized coast, the nearest country within 22.2 km (12 nautical miles). Points farther out, mostly offshore wind, have no country by point. Where the two differ, both are kept.

**Locations.** GEM gives the location of 48.5% of the rows as approximate, “based on using nearest city or other information in research”. The map does not set these points apart; the plant window says which they are. Many approximate points are shared: 134 points carry 20 or more plants each, most of them in China. Such a point marks GEM's approximate location, not a plant's site.

**Data-center flags.** GEM flags two different links between plants and data centers, and we publish both as GEM gives them, without checking them: captive plants that serve a data center (399 units, 390 of them oil and gas, from announced to retired), and nuclear and geothermal units connected to a data center through a power purchase agreement (32 units). The first is a plant within the facility it supplies, as GEM defines captive plants; the second is a contract to buy a plant's power. A plant without a flag may still supply a data center.

**United States.** The U.S. plants of this layer and our U.S. layers from Form EIA-860 are separate sources. We do not reconcile them, and their figures for a state can differ.

### Power plants · Global Energy Monitor · generating units

The 164,672 units behind “Power plants”, one row per GEM unit or phase, with GEM's fields unchanged and the codes we add: base status, size class, countries and data-center flag. GEM gives 44.5% of them an approximate location. The layer is published as files and is not drawn on the map; its rows make up the plants described above.

### Solar plants · GEM / TransitionZero · plants

The TransitionZero units, built into rows by the same rule as “Power plants”. In this version each row holds one unit: 18,732 rows, almost all operating. All are 20 MW or less, so on the map they appear only as you zoom in, at the same zoom levels as plants of the same size in “Power plants”. GEM gives 2.3% of their locations as approximate. The layer is off by default and carries TransitionZero's attribution and logo when switched on. It is licensed for non-commercial use only.

### Solar plants · GEM / TransitionZero · generating units

The 18,732 units behind “Solar plants”, one row per GEM unit or phase with GEM's fields unchanged, under CC BY-NC 4.0. Published as files; not drawn on the map.

## World · Data center power statements · abf-dcpower

The registry of statements on data-center power is a separate dataset, abf-dcpower, with its own DOI ({DOI:abf-dcpower}). It is a set of tables, not a map layer of points or areas: one row for each figure that a source gives in one document about the power of data centers in a country or a part of it. On the map, countries are colored by who names such figures; the figures themselves are in the country card.

| Table | What it holds |
|---|---|
| mentions | 861 statements in 71 countries and territories: the figure as written and converted, what it measures, the territory, the document, its publisher and the author of the figure, the date, the link and the sentence with the figure, word for word |
| country_summary | 628 groups of comparable statements, with the smallest and largest figure named in each |
| country_layer | the 242 countries and territories of the boundary frame, with the category of their sources, for the map |
| corrections_log | every change the builds made to the collected rows, with the rule or reason |

- **A statement, not a measurement.** A row says that a publisher, in a document, named a figure.
  Figures for one country differ because they count different things: all data centers or only
  commercial or AI ones; IT load, the whole site or grid capacity; operation, plans or connection
  requests; different years. The registry does not add them up, average or reconcile them, and it is
  not an estimate of national data-center power.
- **How statements were collected.** AI agents searched 76 countries and territories in two
  collections: 23 in October 2026 (322 statements, with a few documents on Russia added in November)
  and 55 in December 2026 (539 statements), with Ireland and the Netherlands in both. They searched in
  English and in the main languages of official texts, in documents of official bodies, industry
  associations, analysts, brokers and the press, with limits on the number of pages and origins per
  country. Each document was saved with its SHA-256. A figure is published only if a script finds its
  sentence and the figure in the saved copy. The quoted columns hold only words of the document; the
  project's notes are in a separate column, note_en.
- **What is left out.** The power of a single site or the plans of one company; figures for several
  countries together; growth rates without a figure. In the second collection, also figures from
  advertisements of paid market reports, forecasts without a year, totals that a news outlet added up
  itself and, as a rule, figures introduced only by words such as “it is estimated.”
- **What a figure measures.** Operating capacity, capacity under construction, planned capacity,
  grid connection requests, load, electricity consumption, its share of all consumption, a
  forecast for a future year, or additions in a period. A total named for a past or current
  date counts as operating capacity unless the document speaks of construction or plans. Grid
  connection requests are capacity requested, reserved or granted for the connection of projects;
  the grid capacity of data centers already in operation is operating capacity measured on the grid.
  Where the document says so, a power figure is marked as IT load, site power or grid capacity.
- **Who names the figure.** The publisher of the document and the origin of the figure are kept
  apart: a news report of a ministry's figure has the newspaper as publisher and the ministry as
  origin. Official bodies are statistics offices, governments, regulators, grid operators and
  parliaments. A country is colored as having an official figure, an official figure reported by
  others only, non-official sources only, no qualifying figure found, or not checked. The colors show
  who names figures, not how much power there is.
- **Groups and spread.** The country summary groups statements that cover the same territory and the
  same data centers, measure the same thing in the same unit and refer to the same year or forecast
  year. For each group it gives the smallest and largest figure named and links them to their
  statements. This is the spread of the named figures, not an uncertainty range: they are not
  measurements of one quantity, three in four groups hold a single statement, and several statements may
  repeat one source. Statements that name no year form groups of their own, and no spread is shown for
  them.
- **The chart in the card.** One chart for each unit of a territory. Each mark is one statement: its
  color is the indicator, a filled mark is a figure for a past or current year, an outlined mark a
  forecast, and its shape tells which data centers it covers. Indicators share one axis but are
  different measures, and the marks are not joined: they are separate statements, not a time series.
- **Checks.** Every published sentence and figure was found by script in the saved copy of its
  document. Beyond that, the two collections were checked in different ways. In the first, an
  independent agent re-checked 90 statements against the documents (78 confirmed, 9 corrected, 3 left
  unclear). In the second, an AI agent of the project read every row and accepted 539; there was no
  independent re-check. The column verification says how each statement was checked. Numbers are read
  with the number format of the document's language, and every unit spelling must be in the unit table.
  The country summary is recounted from the published statements.
- **Rights.** The quoted sentences and titles remain the text of their publishers; the CC BY 4.0
  license covers the project's compilation. The saved copies are not published: each row gives the
  link, the date and the SHA-256 of the copy that was read. Some pages now ask for cookie consent or
  a subscription before they show the text; when they were read, the text was open.

## Territory index

When you select a country, a region or a county, the territory card lists and counts the records of our world point
layers that lie there. It reads a published index rather than working out positions on the screen. The index gives
each record its country, first-level unit and second-level unit in our boundary frame, with the basis of each
assignment. It is our assignment of source records to the frame, not data of the sources: when the frame gains
levels or countries, we rebuild the index, and the source layers and their DOIs stay as they are.

**Two bases.** Where a source names a unit and we publish a rule for it, the record goes to the unit it names: Atlas
records go to the country they name, in the United States to the county they name, and in 34 other countries, where
the Atlas region field names the frame's first-level units, to the region they name. Otherwise a record goes to the
unit in which its point lies, among the units of its country, or the nearest such unit within 22.2 km (12 nautical
miles); that includes the few records in those countries whose region we cannot match. Each record has one basis
and one chain of units: its region always lies in its country, and a record placed by the region it names is not
given a smaller unit from its point. The card says which basis each layer uses.

**What the card adds up.** The card counts records and adds GEM capacity only within one layer, one type and one
status, as the index declares. It does not add layers to each other: Atlas and Epoch AI stay apart, and so do the GEM
plants and the TransitionZero solar records, which are under a non-commercial license. A plant with units in two
units of the frame is counted in both, so plant counts do not add up across units.

**What to keep in mind.** Most points are not sites. Atlas and Epoch AI points mark towns, and GEM gives about half
of its locations as approximate; such a point can fall in a unit next to the one where the facility is. Records
without a point are counted only for their country, unless they name a county or region we accept. Where the source
names one country and the point lies in another, the card of each country says so. A zero means that the layer has no
record here, within its own coverage and thresholds; it is not proof that there is nothing.

### Territory index · Data centers (abf-dc 0.2.0) · records

The Atlas of Data Center Politics records and Epoch AI sites of abf-dc 0.2.0. Atlas records are assigned by what they
name, as the Atlas counts in abf-dc are; Epoch AI sites by their town point.

### Territory index · Power plants (abf-energy 0.1.0) · generating units

The GEM generating units of abf-energy 0.1.0, assigned by their point. Units rather than plant rows are indexed, so
counts and capacity add up within a type and a status.

### Territory index · Solar plants (abf-energync 0.1.1) · generating units

The GEM units sourced from TransitionZero's Solar Asset Mapper, indexed by the same rule and published in
abf-energync 0.1.1 under CC BY-NC 4.0.

## Administrative boundaries · ADM0, ADM1, ADM2

- **One frame for the whole world.** Natural Earth at 1:10 million, version 5.1.2. Where borders are
  disputed, we use the U.S. government's point of view, because the main sources in this project are
  U.S. federal, with one exception described next. **The boundaries do not express a position of the
  project.** Five disputed areas belong to no country in this view: Abyei, the Ilemi Triangle, the
  Siachen Glacier, the Southern Patagonian Ice Field and Rincón de Artigas. They are drawn with a
  neutral fill, not left blank like the sea.
- **Whole units under another state's control are shown under that state.** Where sources show that
  another recognized state controls whole units of the frame and has made them part of its own
  administrative division, the map shows the state in control and records the other state's claim.
  In this release this applies to Crimea and Sevastopol: under Russian control since 2014 and listed
  among the subjects of the Russian Federation in its Constitution; Ukraine's claim is recorded with
  sources. Areas of the Donetsk, Luhansk, Zaporizhzhia and Kherson regions under Russian control
  since 2022 remain under Ukraine: the rule applies only to whole units, and we found no open dated
  line of control.
- **Areas of disputed control are a separate layer.** The layer contested_areas lists, for each
  area, the state in control, the state that claims it, the date from which control is counted, and
  the documents for both. This release lists two areas: Crimea and Sevastopol.
- **Levels follow each country's own structure**, not whatever a source calls “admin-1”. This
  release:

  | Country | First level | Second level | Source |
  |---|---|---|---|
  | World | 242 countries and territories | — | Natural Earth |
  | United States | 51 (states and the District of Columbia) | 3,144 counties and county-equivalents | U.S. Census Bureau cartographic boundaries 1:500,000, 2023 |
  | France | 18 regions | 101 departments | Natural Earth, merged |
  | United Kingdom | 4 countries | — | Natural Earth, merged |
  | Norway | 15 counties and Svalbard | 357 municipalities | Kartverket, CC BY 4.0, reference date 1 January 2026 |
  | 104 more countries | 1,578 units: the top level of ISO 3166-2 | — | Natural Earth, as is or merged; codes and names from Unicode CLDR |
  | Colombia | 33: 32 departments and the Capital District of Bogotá | — | DANE, Marco Geoestadístico Nacional |
  | Estonia | 15 counties | — | Maa- ja Ruumiamet |
  | Hong Kong | 18 districts | — | Home Affairs Department, via DATA.GOV.HK |
  | Indonesia | 38 provinces | — | Badan Informasi Geospasial, regencies and cities merged into provinces |
  | Ireland | 26 counties | — | Tailte Éireann, CC BY 4.0 |
  | Latvia | 42: 35 municipalities and 7 state cities | — | State Land Service, CC BY 4.0 |
  | Luxembourg | 12 cantons | — | Administration du cadastre et de la topographie, CC0 |
  | Mexico | 32: 31 states and Mexico City | — | INEGI, via OCHA (HDX), CC BY 3.0 IGO |
  | New Zealand | 17: 16 regions and the Chatham Islands Territory | — | Stats NZ, CC BY 4.0 |
  | Peru | 25: 24 departments and Callao | — | Instituto Geográfico Nacional, ODC-By |
  | Philippines | 18 regions | — | provinces via OCHA (HDX), CC BY 3.0 IGO, grouped by law |
  | South Korea | 16 provinces and metropolitan cities | — | Statistics Korea (SGIS) |
  | Taiwan | 22: 6 special municipalities, 13 counties, 3 cities | — | Ministry of the Interior (NLSC), villages merged, OGDL 1.0 |
  | Thailand | 77: 76 provinces and Bangkok | — | via OCHA (HDX), CC BY 3.0 IGO |
  | Vietnam | 34 provinces and cities | — | via OCHA (HDX), CC BY 3.0 IGO |
  | 39 countries | 612 units: the top level of ISO 3166-2 | — | World Bank Official Boundaries, CC BY 4.0; as is or merged; codes and names from Unicode CLDR |
  | Pakistan | 6: 4 provinces, Islamabad Capital Territory and Jammu and Kashmir (Pakistan-administered) | — | World Bank Official Boundaries, with its layer of areas of non-determined legal status |
  | 7 countries | 151 units: Namibia 14, DR Congo 26, Tanzania 31, Chad 23, Mauritania 15, Mali 20, Libya 22 | — | national sources via OCHA (HDX), CC BY 3.0 IGO |

- **The first level of the 104 countries** is the top level of ISO 3166-2, the international
  standard for subdivision codes, as recorded in Unicode CLDR release-48-2. Natural Earth units are
  taken as they are or merged, and only where they match that list code for code. A few written
  corrections apply: subtypes of one level count as one level, such as states and a federal
  district; codes of territories that our frame shows as separate countries are left out; where the
  top level is not administrative, the next one is used, case by case with an official document
  (Guinea-Bissau in this release); small parts of a country that have no code in the list stay in
  the country without a first-level unit, up to 1% of its area; a country where five or more units
  lie inside other units, such as cities inside counties, is held back for review. Names are the
  English names of the codes in CLDR.
- **How the first level was checked.** For every country, a script matched the units to the CLDR
  code list. A random sample of countries, and every country whose units were merged, matched by
  name or left with parts outside any unit, was checked against official national lists by an
  independent AI agent. The verification sample covers countries whose official lists could be
  retrieved. Each country's entry in the boundary registry
  (https://github.com/Geofuturist/ai-buildout-frontier/blob/main/boundaries/boundary_registry.csv)
  records its method, its expected number of units and what it was checked against.
- **National first levels for 15 countries.** Where Natural Earth and CLDR do not match the official
  list, or a reform is not reflected, the first level comes from a national source with an open
  license: the publisher's own file where it could be downloaded, otherwise OCHA's copy on the
  Humanitarian Data Exchange that names the national source. Each country passed four gates before
  its units were published: a license statement found by script on the publisher's page, the file
  with its SHA-256, the number of units equal to an official list or legal act, and unambiguous
  codes.
- **Units defined by law.** Where a law has changed the first level and no file shows it yet, the
  project assembles the new unit from whole units of the source, along their own boundaries, and
  records the law. South Korea: Jeonnam-Gwangju Integrated Special City, created on July 1, 2026 by
  Act No. 21446, is the union of the former South Jeolla Province and Gwangju Metropolitan City. The
  Philippines: the Negros Island Region is Negros Occidental with Bacolod City, Negros Oriental and
  Siquijor (Republic Act No. 12000, Sec. 3); Sulu is assigned to Zamboanga Peninsula under Executive
  Order No. 91 of July 30, 2025.
- **World Bank boundaries.** For 39 countries and Pakistan, the first level comes from World Bank
  Official Boundaries (CC BY 4.0). The World Bank compiles them from the UN's Second Administrative
  Level Boundaries (SALB), the Humanitarian Data Exchange and national sources and does not publish
  the source of each unit's geometry. Each unit is tied to a code of ISO 3166-2 in Unicode CLDR
  through a table the project reviewed; where the World Bank divides a country more finely than that
  first level, its units are merged, for example the districts of Vojvodina in Serbia. The countries
  were chosen where the World Bank's units match the first level of CLDR or of a more recent legal
  act.
- **Pakistan.** The World Bank's units of Pakistan do not include Azad Jammu and Kashmir and
  Gilgit-Baltistan. The project adds as a sixth unit the area that the World Bank's layer of areas
  of non-determined legal status assigns to Pakistan, named Jammu and Kashmir
  (Pakistan-administered), with no ISO 3166-2 code. This follows the World Bank's treatment and
  takes no position on the status of the area.
- **Islands and lakes.** World Bank and OCHA units are not stretched to the frame's coastline: small
  islands, coastal strips and lakes that the frame draws outside them belong to the country but to
  no first-level unit. In small island states this is a large share of the area; where it exceeds 1%
  of a country, the pieces are listed in coverage_v040.csv.
- **Indonesia.** The provinces are merged from BIG's regencies and cities. The map service of the
  source generalized each regency separately, so neighbors did not share one line; overlaps between
  provinces were removed, and narrow gaps remain, listed in the known limitations. Coordinates are
  rounded to four decimal places, following BIG's regulation on sharing geospatial data abroad.
- **Coastlines.** National first levels keep their own coastline, even where it lies outside the
  country outline of the frame; nothing is cut at sea, except in Hong Kong, whose districts include
  sea areas and are shown cut to the coastline of the frame. Islands that other states also claim
  are shown as each national file draws them; the project takes no position on sovereignty.
- **What may be out of date.** For the 104 countries added in version 0.2.0, ADM1 follows the top
  level of ISO 3166-2 as recorded in Unicode CLDR release-48-2; reforms after that release may not
  be reflected. National first levels and the copies of the World Bank and OCHA are as of the dates
  of their files. Algeria and Burkina Faso reorganized their first level, and no open boundaries of
  the new division were found; the World Bank's boundaries of the new first level of Burundi and
  Ethiopia are not yet checked against an official document. They show national borders only, like
  the other countries and territories without a checked first level. An outdated division on a site
  about checkable data would be worse than none.
- **Fitting national data to the frame.** National, World Bank and OCHA boundaries are fitted to the
  frame along land borders with neighbors only, within about 11 km of the border. The coastline
  stays as in the source.
- **Two geometries.** Calculations use each source at full resolution: for the United States, the
  Census 1:500,000 files; for Norway, the 15 countries with national first levels and the 47
  countries from the World Bank and OCHA, the source files, published as analysis files. The map
  shows a version simplified with a tolerance of 0.0005 degrees, about 50 m; no unit changes its
  area by more than 2%. Indonesia is not simplified further: the source is already generalized. Both
  geometries carry the same unit codes, so what you see is what we counted on. The subdivisions of
  the other countries come from Natural Earth and are generalized: they are not the official
  national boundaries.
- **Cut to the country.** First-level units are cut to the outline of their country. Where Natural
  Earth draws a unit beyond that outline, the part outside is left out and listed in the validation
  report; the largest is 2,268 km² of Ladakh (IND-1-LA) inside the outline of China in this point of
  view.
- **Unit codes.** Countries: ISO 3166 three-letter codes (`USA`). Subdivisions:
  `{country}-{level}-{national code}`, for example `USA-1-51` (Virginia) or `USA-2-51059` (Fairfax
  County). For the 104 countries added in version 0.2.0, the national code is the ISO 3166-2 code:
  `POL-1-24` is Silesia. France keeps its INSEE codes (`FRA-1-84`). Crimea and Sevastopol, shown
  under Russia, carry codes of Russia's OKATO classifier (`RUS-1-35`, `RUS-1-67`), because ISO
  3166-2 lists them under Ukraine.
  For the 15 countries with national first levels, the national code is the code of the source
  (`PHL-1-18` is the Negros Island Region, `TWN-1-64000` is Kaohsiung), or the ISO 3166-2 code for
  Luxembourg and Ireland. A unit assembled by the project carries a code made of the source codes it
  joins: `KOR-1-X2436`.
  For World Bank units, the code ends with the ISO 3166-2 suffix (`KAZ-1-43` is Kyzylorda Region).
  For the countries from OCHA's copies, it ends with OCHA's P-code, which need not follow ISO
  numbering (`TZA-1-01` is Dodoma, ISO TZ-03). Jammu and Kashmir (Pakistan-administered) is
  `PAK-1-XJK`.
- **Checks run at every build.** No overlaps between units. No gaps except a reviewed list of seas,
  disputed areas and slivers. No land outside every country: the country layer is compared with the
  land of the Natural Earth admin-1 file, and an uncovered area of 100 km² or more stops the build.
  We added this check after version 0.1.0 left Adjara, part of Georgia, outside every country;
  version 0.2.0 corrects it. Every unit inside its parent. Unit counts as expected. Subdivisions
  are published only for countries whose entry in the boundary registry has been verified.
  Between national first levels and their neighbors, overlaps above 0.05 km² stop the build; for
  Indonesia, whose coordinates are rounded, the limit is 1 km² per pair and 5 km² for the country.
  Two overlaps between islands claimed by more than one state are listed with the reason and
  allowed. All units of the previous version are compared with it by hash.
  Along long shared borders, the two lines may carry vertices at different spacing; measured as they
  are, they show slivers of false overlap. Before measuring an overlap that fails the limit, the
  build therefore adds vertices to both lines every 0.001 degrees and measures again; in this
  release one pair passed only after that (Kazakhstan and Russia, 0.056 km² before, 0.00005 km²
  after), while a test with a real overlap of 0.121 km² still fails.
- **License.** CC BY 4.0 for the boundary set. Each unit carries its own source and license: Natural
  Earth (public domain), the U.S. Census Bureau (public domain), Kartverket, Stats NZ, Tailte
  Éireann and the State Land Service of Latvia (CC BY 4.0), World Bank Official Boundaries (CC BY
  4.0), Luxembourg (CC0), Peru (ODC-By), Taiwan (Open Government Data License 1.0), OCHA's copies
  (CC BY 3.0 IGO), and the terms of DANE, DATA.GOV.HK and data.go.kr; the boundaries of Indonesia
  are published by BIG without license terms and are included on the basis of Indonesian copyright
  law. Codes and English names of the first level come from Unicode CLDR (© Unicode, Inc., Unicode
  License v3).

## Counties, county-equivalents and cities

“County” on this site means a county or county-equivalent as the Census defines it. In Virginia that
is 133 county-equivalents (95 counties + 38 independent cities). Independent cities are separate
units: St. Louis city and St. Louis County in Missouri are two rows, not one. Connecticut appears as
9 planning regions, as in the 2023 Census files, not as its 8 former counties. Areas are computed in
equal-area projections.

## Downloading and citing

- **Formats.** Every layer comes as GeoParquet (the main format, readable by GeoPandas and DuckDB),
  gzipped GeoJSON and CSV without geometry. Map tiles are for display only. The data-center power
  statements come as tables in CSV and Parquet.
- **Joining.** Join on `unit_id`, or in U.S. layers on the five-digit `fips` code. Read codes as
  text, or leading zeros disappear.
- **Stable links.** Files sit at fixed, versioned addresses. A new version gets a new address, and
  old ones keep working. The current version is listed in `manifest/latest.json` with file sizes
  and checksums.
- **Citing.** Cite the layer, the version and the DOI of its dataset: {DOI_layers} for the U.S.
  energy layers, {DOI:abf-fra} for France, {DOI:abf-dc} for the data centers of the world,
  {DOI:abf-dcpower} for the data-center power statements, {DOI_boundaries} for the boundaries. Each
  layer card gives a ready citation, and each pop-up gives one for the single record. Please also
  credit the original source as its license requires. The attribution text of each layer is in its
  metadata and on the Sources and licenses page.

## What we checked

**On every build, for every layer:**
- every input file is fingerprinted (SHA-256), and the fingerprint is published in the layer's
  metadata;
- if an input is missing or incomplete, the build stops, so a failed download cannot turn into
  zeros;
- field names and types are checked against the layer's declared schema;
- every county layer lists each unit of the frame exactly once, and every unit code exists in
  abf-boundaries;
- the totals in the published files equal the totals of the build.

**Against the source:**
- **Generation.** The capacity of operating generators in the EIA-860 workbook equals the layer
  total plus the three offshore wind plants outside every county.
- **Interconnection queue.** The active requests in the Queued Up workbook equal the requests in the
  layer plus the excluded groups listed in its known gaps, both in number and in megawatts.
- **Transmission lines, county.** The kilometer totals are checked against the “has any line”
  field. The two counties where they disagree because of rounding are listed in the layer's known
  gaps.
- **Transmission lines, county and segments.** A script checks the license statement against the
  copy of the publisher's metadata.
- **Transmission lines, segments.** Every segment ID is unique.

**France:**
- **Generation.** The department values plus the rows left out (no department code; Saint-Pierre-et-
  Miquelon, Saint-Barthélemy, Saint-Martin) equal the capacity of operating installations in the
  register, to the kilowatt.
- **Electricity consumption.** The department values equal the source total for 2024, in every
  column. Department totals were compared with the municipal file of the same source.
- **Transmission lines.** When the layer was built, the department totals were checked against the
  length of all line segments inside the 94 departments.
- **Data centers.** Every published record was re-checked by an independent AI agent; samples of
  the records left out were checked for misses (see the layer section).
- **Regions.** Generation: the region values plus the rows left out equal the register total, and
  each region differs from the sum of its departments exactly by its rows without a department
  code. Transmission lines: region totals equal the sums of the department totals. Consumption: the
  regions add up to the total of the regional file and were compared with the department values.

**World data centers:**
- the country counts add up to the records of the point layer, and every country of the frame is listed once;
- the counts by place and by county add up to the records of the point layer, and every U.S. record is either counted under
  one county or listed with the reason it is not;
- every record has either a town point or a unit, never both;
- power: at most one layer of the release gives megawatts, and no site has two power values;
- a random sample of places and of checks.csv cells was checked by an independent AI agent (see the layer section).

**World power plants:**
- the units of both datasets add up to the 183,404 units of GEM's table, and the capacity by type and status to the table's capacity; the TransitionZero rule selects exactly the units with a TZ ID;
- the plant rows add up to the units of their dataset, and every unit is in one row;
- every unit has a country by GEM's table and in our frame; a second build gives identical files.

**Against our earlier Virginia pipeline.** When we first built these layers in September 2026, on
the 2024 edition of EIA-860 and the 2025 edition of Queued Up, we compared them with the pipeline
behind version 1.0 for Virginia's 133 county-equivalents:
- demand matched in all 133;
- the queue differed in 1, explained by including all grid regions instead of one;
- generation differed in 10. These are 5 pairs of neighboring units, together 0.7% of Virginia's
  capacity: plants near a boundary landed on the other side, because the old and new boundary files
  are drawn slightly differently.

**Published files do not change.** Once a version is published, its files are fixed, and every new
publication checks them by checksum. Corrections come as a new version.

## Known limitations

- **Generation** covers generators operating at the end of the edition year. Generators that
  entered service later are missing until the next edition.
- **Demand** is modeled and spread by population, so it may misplace large single loads.
- **Transmission** comes from an archive whose newest record is from September 2024, and the
  source is no longer updated. Some lines have no recorded voltage.
- **The queue** lists requests, not plants that will be built, and generation, not demand.
- **Alaska and Hawaii** are not covered, and in the queue layer neither is Connecticut.
- **France, transmission** comes from a copy with data as of June 2023 and is published only as
  department totals. Corsica and the overseas departments are not covered.
- **France, data centers** is a lower bound: data centers registered under names and operators we
  could not identify are missed, and the points are at commune precision.
- **World data centers** are placed at towns, not at sites; 22.3% of Atlas records have no place below the country, and a town taken from the record name is the same town as the address gives in about 87% of tested cases. The county counts follow the county each Atlas record names; 124 U.S. records name none we can identify, and 17 units are shown as not covered.
- **World power plants:** GEM's thresholds leave out small plants; GEM's trackers have different dates; about half of the plant points in abf-energy are approximate, and the map does not set them apart; solar capacities mix AC and DC values; data-center flags are GEM's and unchecked; U.S. figures are not reconciled with EIA-860.
- **Data-center power statements** cover 71 countries and territories; in four more no qualifying figure was
  found, and the others are not checked yet. Figures differ by what they count, their basis and their year, and most
  power figures do not say whether they are IT load, site power or grid capacity. In 24 of the 71 official figures are
  known only as reported by others, mostly the media. The 539 statements added in December 2026 were read by the
  project's AI reviewer but not independently re-checked. Statements made after December 23, 2026 are not included.
- **Boundaries** outside the United States, Norway and 62 countries with national sources or World
  Bank and OCHA compilations are generalized at 1:10 million; first levels of 104 countries follow
  CLDR release-48-2, which may miss later reforms. 72 countries and territories have national
  borders only. National files keep their own coastlines and the islands they claim; World Bank and
  OCHA units leave small islands and lakes outside, most visibly in small island states. In
  Indonesia, narrow gaps remain between provinces. Crimea and Sevastopol are shown under Russia, the
  state in control, by a stated rule; Ukraine's claim is in the layer contested_areas.

## What we do not publish

- **Vulnerability of specific facilities**: how they could be reached or disabled, single points
  of failure, security.
- **How long a specific facility could run without the grid**: fuel, permitted generator hours,
  backup configuration. Such figures appear only as totals for regions or classes, never for fewer
  than three facilities.
- **Locations withdrawn for security.** If the publisher of infrastructure locations withdraws them
  and gives security as the reason, we do not republish older copies. We publish totals by area
  instead. This is why France's transmission lines appear only as department totals.
- **Classification details of installations**: for the French data-center layer, the
  classification headings, regime, equipment and inspection contents from the register.
- **More than one power value for a site.** Where two sources give power for the same site on different bases, we publish one value per site.
- **Substations from OpenStreetMap.** We built this layer, but it is not in this release: coverage
  is uneven, and its license (ODbL) would carry over to any file it is merged into.
- **A composite score.** See below.

## Why there is no index

Version 1.0 of this site, in April 2026, published a “grid feasibility index” for Virginia's 133
county-equivalents. While building a national version, we checked the index against its raw inputs
and dropped it.

- **The transmission term was demand under another name.** In 128 of the 133 units it hit a cap set
  at half of adjusted peak demand. In those rows it was exactly 0.5 × demand, so its 0.9995
  correlation with demand was an identity, not a finding.
- **The cap threw away most of the transmission signal.** Across those 128 rows the median import
  estimate fell from 1,281 MW to 41 MW (from 1,230 to 38 MW across all 133), and 94.5% of the total
  by sum.
- **The “severe” band held only artifacts.** Five units sat at −1.0: places with no generation and
  no transmission lines at all. Forty more sat at exactly −0.5, the floor the formula could not go
  below.

An index asks readers to trust its author. Layers ask them to trust EIA, NLR, HIFLD and LBNL, and
then let them check. The version 1.0 methodology is archived at {archive_v1_url}.

## How this was built

One researcher, working with AI coding assistants. The code is public on GitHub
(https://github.com/Geofuturist/ai-buildout-frontier) under the MIT license. AI tools helped write
the code and these texts, but they are not a source: every value comes from a file listed in the
layer's metadata, and the checks above are scripts, not model output.

**Found an error?** Open an issue on GitHub. Corrections are listed with the version that fixes
them.
