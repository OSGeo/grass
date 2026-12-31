## DESCRIPTION

*g.manual* displays the manual pages of GRASS in HTML and MAN format.

## NOTES

The HTML pages come from the documentation site installed with GRASS.
When a page is not there, e.g., when the site was not built or the page
belongs to an addon, *g.manual* opens the page in the online manual at
<https://grass.osgeo.org>, which includes the addons from the official
repository. When the page is not online either, or there is no
connection, *g.manual* running in a terminal displays the page there as
with the **-m** flag, and ends with an error otherwise.

The name of the browser is defined in the environment variable
`GRASS_HTML_BROWSER`. For most platforms this should be an executable in
your PATH, or the full path to an executable. See
[variables](variables.md) for details.

## EXAMPLES

Show index page in the browser.

```sh
g.manual -i
```

Show manual page of *[d.vect](d.vect.md)* module in the browser.

```sh
g.manual d.vect
```

Show module manual page in terminal.

```sh
g.manual -m d.vect
```

## AUTHOR

Markus Neteler
