# Reference checks

Checked November 28, 2026 against publisher records, registered DOI metadata,
and the relevant paper text or abstract. The original eight DOI links returned an HTTP
302 redirect to their registered publisher pages. None returned a missing-DOI
response. ACM and IEEE sometimes require a browser check or institutional
access, so a blocked automated fetch is recorded separately from a dead link.

The report cites published journal or proceedings versions. The titles,
authors, publication years, venues and page ranges agree with their registered
records. Flent also has an EAI record dated 2018; our citation uses the ACM
proceedings DOI and its 2017 publication date. Conference and journal versions
of Sizing Router Buffers and DCTCP have different DOI prefixes; the report
consistently uses their conference versions.

| Key | Published source | Claim checked in the report |
|---|---|---|
| red | Floyd and Jacobson, IEEE/ACM Transactions on Networking 1(4), 397 to 413, 1993. [Published record](https://doi.org/10.1109/90.251892); [author's abstract](https://icir.org/floyd/abstracts.html). | RED detects incipient congestion and drops or marks before queue overflow. |
| buffers | Appenzeller, Keslassy and McKeown, SIGCOMM 2004, 281 to 292. [Published record](https://doi.org/10.1145/1015467.1015499). | Flow multiplexing changes buffer requirements under the paper's backbone assumptions. The report does not transfer its quantitative bound to our two-Mac experiment. |
| dctcp | Alizadeh and colleagues, SIGCOMM 2010, 63 to 74. [Published record](https://doi.org/10.1145/1851182.1851192); [Microsoft Research](https://www.microsoft.com/en-us/research/publication/data-center-tcp-dctcp/). | Small latency-sensitive flows compete with bulk transfers; DCTCP combines ECN feedback with endpoint congestion control. |
| cake | Hoiland-Jorgensen, Taht and Morton, IEEE LANMAN 2018, 37 to 42. [Published record](https://doi.org/10.1109/LANMAN.2018.8475045); [publisher abstract](https://ieeexplore.ieee.org/abstract/document/8475045). | CAKE combines shaping, queue management, flow and host fairness, and differentiated service for home gateways. Our bounded classification rule is our experimental configuration. |
| codel | Nichols and Jacobson, Queue 10(5), 20 to 34, 2012. [Published record](https://doi.org/10.1145/2208917.2209336). | CoDel uses packet sojourn time and persistent delay to distinguish standing queues from short bursts. Our FQ-CoDel result does not isolate CoDel from scheduling. |
| bufferbloat | Gettys and Nichols, Communications of the ACM 55(1), 57 to 65, 2012. [Published record](https://doi.org/10.1145/2063176.2063196). | Excessive persistent buffering can harm interactive response even when bulk throughput appears healthy. It does not establish the cause of our observed Wi-Fi delays. |
| tail | Dean and Barroso, Communications of the ACM 56(2), 74 to 80, 2013. [Published record](https://doi.org/10.1145/2408776.2408794); [Google Research](https://research.google/pubs/the-tail-at-scale/). | Slow component responses can dominate distributed-service latency at scale. Our synthetic request stream is not a validated production-service model. |
| flent | Hoiland-Jorgensen, Grazia, Hurtig and Brunstrom, 11th EAI VALUETOOLS proceedings, 120 to 125, 2017. [Published record](https://doi.org/10.1145/3150928.3150957); [EAI abstract](https://eudl.eu/doi/10.4108/eai.5-12-2017.2274750). | Flent coordinates traffic, metadata collection and repeatable analysis. Our pipeline uses its own workload and does not claim to execute Flent. |

CoDel's sojourn-time discussion was checked in the published article text,
including its distinction between transient and persistent queues. Bufferbloat's
latency argument was checked in the article text. The bibliography retains the
publisher DOI for each, even where a university-hosted copy was used to read it.
All numerical results in our findings come from our retained experiment records,
not from these papers. Bibliography compilation must resolve all ten scholarly reference keys.

The measured prediction revision adds two published JMLR articles, checked on
November 29, 2026 against the journal records. Both publisher pages opened
successfully and give the titles, authors, year, volume and pages used here.

| Key | Published source | Claim checked in the report |
|---|---|---|
| selection | Cawley and Talbot, JMLR 11, 2079 to 2107, 2010. [Journal record](https://jmlr.org/papers/v11/cawley10a.html). | Model selection can overfit an evaluation criterion; tuning and performance evaluation need separation. Our nested block validation addresses that issue without claiming prospective validation. |
| sklearn | Pedregosa and colleagues, JMLR 12, 2825 to 2830, 2011. [Journal record](https://jmlr.org/papers/v12/pedregosa11a.html). | Scikit-learn provides the supervised and unsupervised implementations. The paper is a software reference, not evidence that our fitted models are accurate. |

Experiment C adds RFC 9293, Transmission Control Protocol (TCP), edited by Wesley M. Eddy, August 2022, DOI 10.17487/RFC9293. The [RFC Editor version](https://www.rfc-editor.org/rfc/rfc9293.html) was reachable on November 29, 2026 and supports the transport semantics. This technical standard is additional to the ten scholarly publications, not a replacement for one.
