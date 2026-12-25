# 402: figures quoted on the "Have you tried?" page from another project

`other_project.json` copies four results from the public reports of the CVDP RTL Agent, with the report and commit of each. That project is by the same author,
on small RTL problems with a different agent. Its figures suggest what to expect here; they do not measure FPGA Force. The page is written in
`site/questions/questions.yaml`.

## Records

- `other_project.json`: each figure with the public report it was read from and that report's commit.

## Reproduce

Open the report named in `other_project.json` at its commit and compare the figure. Then `python site/export.py --check` shows that the page's data
(`site/data/questions.json`) matches this file and `site/questions/questions.yaml`.

## Known gaps and limits

- The figures were read from the other project's reports, not measured again here.
- Its tasks, agent and tests differ from FPGA Force's, so the figures are not a comparison between the two.
- The file is a copy: a later correction in the other project does not reach it by itself.
