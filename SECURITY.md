# Security

## Supported versions

Only the last release of math3-agent gets security fixes.

## Report a problem

Do not open a public issue for a security problem. Use the private report of GitHub: on the tab "Security" of the repository, choose "Report a vulnerability". Say which version you use, what you did, and what happened.

You get an answer within seven days. When the problem is real, the fix comes in a patch release, and the release notes name the problem after the fix is out.

## Scope

`mhb` reads the files of a handbook and runs pandoc, Tectonic and the figure programs of the handbook. The figure programs are Python code: run `mhb figs` only on a handbook that you trust.
