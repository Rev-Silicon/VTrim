# VTrim literature: curated links

This folder holds **links only**. Do not commit PDFs, publisher full texts, paywalled copies or
screenshots of them. Some publishers' licences forbid redistribution, and the repository may become
public. Keep personal copies outside the repo, or use your library's access.

- The full annotated list (relevance, evidence type) is [`../../docs/REFERENCES.md`](../../docs/REFERENCES.md).
- BibTeX is in [`../references.bib`](../references.bib). Cite by key, e.g. `mattar2026vtc`.
- How VTrim is positioned against this work is in [`../../docs/PRIOR_ART.md`](../../docs/PRIOR_ART.md).

Access labels: **[free]** = full text free to read (arXiv, PMC, open-access journal, public-access
manuscript, Google Patents, official site); **[abstract]** = landing page or abstract free, full
text through a library subscription; **[record]** = institutional or index record.

---

## Read first (about 4–5 hours in total, in this order)

1. **Competition guide**: pp. 7–8 (submission rules, academic integrity, "own original
   contribution must be clearly identified"), pp. 18–19 (Stage 2 rubric, where Innovation is 20%)
   and p. 20 (presentation format). `semi2026guide` [free]
   https://semifoundation.org/wp-content/uploads/2026/09/SEMI_CTF-Competition-Guide_Final.pdf
2. **imec on monolithic CFET and the outer-wall forksheet**: the two architecture pages the spec
   cites. Note that CFET Vth is set *at fabrication* through middle dielectric isolation.
   `imec2026mcfet`, `imec2025outerwall` [free]
   https://www.imec-int.com/en/articles/performance-boosters-scale-monolithic-cfet-across-multiple-logic-technology-nodes
   https://www.imec-int.com/en/articles/outer-wall-forksheet-bridge-nanosheet-and-cfet-device-architectures-logic-technology
3. **FeFET background**: the HfO2 FeFET review. `mulaosmanovic2021review` [abstract]
   https://doi.org/10.1088/1361-6528/ac189f (PubMed record https://pubmed.ncbi.nlm.nih.gov/34320479/)
4. **Dual-port FeFET**: the closest *device-topology* precedent, with a ferroelectric write gate
   separate from the read gate. `zhao2023dualport` [free preprint] https://arxiv.org/abs/2305.01484
   and `mulaosmanovic2021doublegate` [abstract] https://doi.org/10.1039/D1NR05107E
5. **FeFET offset trim in a 28 nm converter**: the closest *ferroelectric-trim* precedent. Read
   which results are measured and which are post-layout simulation. `mattar2026vtc` [free]
   https://arxiv.org/abs/2610.05016
6. **HCI-trimmed SRAM sense amplifiers**: the closest *application* precedent. Read the abstract,
   then the patent's claims for the measure-then-stress loop. `kawasumi2010hci` [abstract]
   https://doi.org/10.1109/JSSC.2010.2065750 and `kawasumi2011hcipatent` [free]
   https://patents.google.com/patent/US8077499B2/en
7. **Charge-trap-transistor trim**: nonvolatile trim with no new materials, the hardest baseline to
   beat on process cost. `khan2017ctt` https://doi.org/10.1109/LED.2016.2633490 and
   `zeinali2026ctt` https://doi.org/10.1109/LSSC.2026.3656261 [abstract]
8. **Ferroelectric compensation of device variability (display TFTs)**: the same purpose in a
   different device class. `joch2024igzo` [record] https://publica.fraunhofer.de/handle/publica/475110
9. **Spec [4] and [5], FeFET variability and HZO interfaces**: `glasmann2025variability` [record]
   https://www.nist.gov/node/1904656 and `chae2021hzo` [free]
   https://pubs.rsc.org/en/content/articlehtml/2021/na/d1na00230a

After these, read [`../../docs/PRIOR_ART.md`](../../docs/PRIOR_ART.md) sections 5–7.

---

## By topic

### Competition and toolchain
- `semi2026ctf`, competition homepage [free]: https://semifoundation.org/chip-the-future-challenge/
- `devsim_docs`, DEVSIM documentation [free]: https://devsim.org/ (source: https://github.com/devsim/devsim)
- `sanchez2022devsim`, DEVSIM in JOSS [free]: https://doi.org/10.21105/joss.03898
- `ngspice_manual`, ngspice manual [free]: https://ngspice.sourceforge.io/docs.html
- `bsimcmg_web`, BSIM-CMG [free]: https://bsim.berkeley.edu/models/bsimcmg/ (manual: https://bsim.gitbooks.io/bsimcmg/)

### CFET and forksheet
- `imec2022cfet`, imec puts CFET on the roadmap [free]: https://www.imec-int.com/en/articles/imec-puts-complementary-fet-cfet-logic-technology-roadmap
- `irds2022mm`, IRDS 2022 More Moore (CFET projection; variability in section 4.2.9) [free]: https://irds.ieee.org/images/files/pdf/2022/2022IRDS_MM.pdf
- `moore2023spectrum`, Intel, Samsung and TSMC stacked-transistor demos (news) [free]: https://spectrum.ieee.org/cfet-intel-samsung-tsmc
- `derbyshire2024cfet`, monolithic vs sequential CFET (trade press) [free]: https://semiengineering.com/building-cfets-with-monolithic-and-sequential-3d
- `ryckaert2018cfet` [abstract]: https://doi.org/10.1109/VLSIT.2018.8510618
- `weckx2019forksheet` [abstract]: https://doi.org/10.1109/IEDM19573.2019.8993635
- `liao2024cfet`, TSMC monolithic CFET inverter [abstract]: https://doi.org/10.1109/IEDM50854.2024.10873334
- `radosavljevic2023stacked`, Intel stacked inverter [abstract]: https://doi.org/10.1109/IEDM45741.2023.10413678
- `frougier2019cfetgate`, independent tier gates (patent) [free]: https://patents.google.com/patent/US10510622B1/en

### Variability and sense amplifiers
- `kola2025cfet`, CFET variability simulation [free]: https://doi.org/10.3390/nano15171306
- `pelgrom1989matching`, matching theory [abstract]: https://doi.org/10.1109/JSSC.1989.572629
- `razavi2015strongarm`, StrongARM latch tutorial (the sense-amp topology) [abstract]: https://doi.org/10.1109/MSSC.2015.2418155

### Ferroelectric hafnia and FeFET
- `boscke2011hfo2` [abstract]: https://doi.org/10.1063/1.3634052
- `khan2020fefet`, future of FeFET technology [free accepted manuscript]: https://par.nsf.gov/biblio/10243505
- `trentzsch2016fefet`, 28 nm HKMG FeFET [abstract]: https://doi.org/10.1109/IEDM.2016.7838397
- `kim2025mpb`, hafnia around stacked GAA nanosheets [free]: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12079460/

### Separate ferroelectric gate, split gate, back gate
- `nazzari2025rfet`, HZO under polarity gates [free]: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11843533/ (preprint https://arxiv.org/abs/2404.19535)
- `katsouras2015dualgate`, dual-gate organic FeFET [free]: https://www.nature.com/articles/srep12094
- `wen2022hzo`, double-gate vs back-gated HZO FeFET modelling [free]: https://doi.org/10.3389/fnano.2022.900592
- `cristoloveanu2025febox`, ferroelectric BOX [abstract]: https://doi.org/10.1016/j.sse.2024.109052
- `mattar2026fefet`, FeFET multilevel delay calibration macro [free preprint]: https://arxiv.org/abs/2504.03925
- Patents [free]: `sharma2024doublegate` https://patents.google.com/patent/US11895846B2/en,
  `vanhoudt2025splitgate` https://patents.google.com/patent/US12439673B2/en,
  `cheng2021febackgate` https://patents.google.com/patent/US10903332B2/en,
  `zhang2024nanosheetfe` https://patents.google.com/patent/US11973141B2/en

### Post-fabrication trimming and offset calibration
- `chan2016bodybias`, per-sense-amp body-bias trim with a search controller (Altera) [free]: https://patents.google.com/patent/US9384791B1/en
- `maffitt2020mramtrim`, MRAM sense-amp trim (IBM) [free]: https://patents.google.com/patent/US10726897B1/en
- `pan2002hcitrim`, staged hot-carrier trim [free]: https://patents.google.com/patent/US6380506B1/en
- `patel2017fgmismatch`, floating-gate mismatch correction (TI) [free]: https://patents.google.com/patent/US9787263B2/en
- `hasler2001autozero`, autozeroing floating-gate amplifier [abstract]: https://doi.org/10.1109/82.913189
- `feng2020fdsoi`, FDSOI back-gate comparator calibration [abstract]: https://doi.org/10.1109/LASCAS45839.2020.9069018
- `miyahara2008comparator`, self-calibrating comparator [abstract]: https://doi.org/10.1109/ASSCC.2008.4708780
- `tschanz2002abb`, adaptive body bias [abstract]: https://doi.org/10.1109/JSSC.2002.803949

### HZO stack reliability and low-temperature processing
- `tan2021sinx`, SiNx interlayer, >10^10 cycles [free]: https://arxiv.org/abs/2103.08806
- `tian2021interlayer`, interlayer and charge trapping [free preprint]: https://arxiv.org/abs/2107.03854
- `toprasertpong2022breakdown`, breakdown-limited endurance [free]: https://doi.org/10.3389/felec.2022.1091343 (preprint https://arxiv.org/abs/2301.03742)
- `ravikumar2026firstswitch`, first-switch effect [free]: https://arxiv.org/abs/2601.21107
- `yu2023hzo`, sub-5 nm HZO interfacial layer [abstract]: https://doi.org/10.1109/TED.2023.3270397
- `pesic2021variability`, 3D FeFET variability (IRPS 2021) [abstract]: https://doi.org/10.1109/IRPS46558.2021.9405118

---

## Adding a source

1. Find it yourself and open the landing page, arXiv page, Crossref record or Google Patents page.
   Never add a citation from memory or from an AI summary alone.
2. Add the entry to `docs/REFERENCES.md` (with relevance and evidence type) **and** to
   `research/references.bib` under the same key. Then add a link here only if a teammate should
   read it.
3. For patents, copy the publication number exactly as Google Patents shows it (e.g.
   `US9384791B1`).
4. Mark how deeply you read it: metadata, abstract or full text.
