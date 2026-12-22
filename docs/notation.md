# The registry of notation and the checks of a pull request

`notation/registry.yaml` of the handbook is one file for all the volumes. The build writes out the macro of each entry in each formula of every book, in English and in each language. So a change to one entry can change formulas of volumes that the change does not name.

## The rule

A pull request of a volume runs `mhb check --volume X --no-web` and `mhb check --volume X --lang vi --no-web` on its own volume only. It does not check the other volumes, and it does not render their formulas. This is the rule, and it stays the rule:

- The check of the registry itself runs in every check, for every entry, whatever the volume. A macro that is a command of LaTeX or KaTeX (site/katex-commands.txt), with a body that is not the body of the command, is the fault S003 in every check. This is the case that changes formulas of every book: on December 22, 2026, `\leftarrow` and `\Pr` of C9 (math3-handbook#2823) changed each `\leftarrow` and each `\Pr` of every volume, and the release stopped with 480 P003 faults.
- A macro that the LaTeX of its entry holds, as `\leftarrow` for `. \leftarrow .`, or that is the LaTeX without its dots, only names the symbol. The build does not replace it, so it changes no formula.
- A new macro that no command of LaTeX or KaTeX has can change only the formulas that write it. Before the entry, such a formula did not render, so no released formula changes.
- A new LaTeX for an entry that is already there changes each formula that writes its macro, in every volume. The meaning stays the same (else it is a new symbol), so the formulas stay correct, but one of them may not render.
- `mhb check --no-web` renders the formulas of the checked volume with the KaTeX of the site, with the macros written out (P003). A formula of another volume that a registry change breaks shows at the next check of that volume, and at the latest at the release, which renders each formula of every volume.

A pull request that changes the registry and wants more than this can run `mhb check --no-web` with no `--volume`. That checks all the volumes, and it takes long.
