#!/usr/bin/env python3

"""
Generates keywords.html file for core and optionally for addons modules.

Usage:

Generate core modules keywords HTML page

python man/build_keywords.py <path_to_core_modules_html_man_files>

Generate core modules and optionally inject addons keywords HTML page

python man/build_keywords.py <dir_path_to_core_modules_html_man_files>
    <dir_path_to_addons_modules_html_man_files>

If called without parameters, ARCH_DISTDIR environment variable is used
to determine the path to core documentation. If parameters are provided,
the variable is ignored, but it must be set regardless.

@author Luca Delucchi
@author Tomas Zigo <tomas.zigo slovanet.sk> - inject addons modules keywords
@author Martin Landa - Markdown support
"""

import glob
import os
import sys

from build import (
    grass_version,
    write_footer,
)

keywords_to_hide_in_overview = [
    "General",
    "Misc",
]

year = os.getenv("VERSION_DATE")


def get_module_man_file_path(man_dir, addons_path, module, addons_man_files):
    """Get module manual HTML file path

    :param str module: module manual HTML file name e.g. v.surf.rst.html
    :param addons_man_files: list of HTML manual files

    :return str module_path: core/addon module manual HTML file path
    """
    if addons_path and module in ",".join(addons_man_files):
        module_path = os.path.join(addons_path, module)
        module_path = module_path.replace(
            os.path.commonpath([man_dir, module_path]),
            ".",
        )
    else:
        module_path = f"./{module}"
    return module_path


def build_keywords(main_path, addons_path):
    from build_html import header1_tmpl, headerkeywords_tmpl, man_dir

    keywords = {}

    main_doc_dir = main_path or man_dir

    files = glob.glob(os.path.join(main_doc_dir, "*.html"))
    if addons_path:
        addons_man_files = glob.glob(os.path.join(addons_path, "*.html"))
        files.extend(addons_man_files)
    else:
        addons_man_files = []

    for in_file in files:
        fname = os.path.basename(in_file)
        with open(in_file) as f:
            lines = f.readlines()

        # TODO maybe move to Python re (regex)
        try:
            index_keys = lines.index("<h2>KEYWORDS</h2>\n") + 1
        except Exception:
            continue
        try:
            keys = []
            for k in lines[index_keys].split(","):
                keys.append(k.strip().split(">")[1].split("<")[0])
        except Exception:
            continue

        # No keywords in file is allowed because some non-tool pages don't have
        # keywords, so we don't check for that specifically (only set but broken
        # keywords are flagged).

        for key in keys:
            if not key:
                print(
                    f"Warning: Empty keyword in {fname}, all keywords: {keys}",
                    file=sys.stderr,
                )
                continue
            if key not in keywords.keys():
                keywords[key] = []
                keywords[key].append(fname)
            elif fname not in keywords[key]:
                keywords[key].append(fname)

    for keyword in keywords_to_hide_in_overview:
        try:
            del keywords[keyword]
        except Exception:
            try:
                del keywords[keyword.lower()]
            except Exception:
                continue

    def create_char_list(keywords):
        """Create a dict with the first letters and corresponding first keywords.

        This list it is useful to create the TOC using only the first character
        for keyword.
        """
        char_list = {}
        for key in sorted(keywords.keys()):
            firstchar = key[0].lower()
            if firstchar not in char_list.keys():
                char_list[str(firstchar)] = key
            elif firstchar in char_list.keys():
                if key.lower() < char_list[str(firstchar)].lower():
                    char_list[str(firstchar.lower())] = key
        return char_list

    with open(os.path.join(main_doc_dir, "keywords.html"), "w") as keywordsfile:
        keywordsfile.write(
            header1_tmpl.substitute(
                title=f"GRASS {grass_version} Reference Manual - Keywords index"
            )
        )
        keywordsfile.write(headerkeywords_tmpl)
        keywordsfile.write("<dl>")
        sortedKeys = sorted(keywords.keys(), key=lambda s: s.lower())

        for key in sortedKeys:
            keyword_line = (
                '<dt><b><a name="{key}" class="urlblack">{key}</a></b></dt><dd>'.format(  # noqa: E501
                    key=key
                )
            )
            for value in sorted(keywords[key]):
                man_file_path = get_module_man_file_path(
                    man_dir=main_doc_dir,
                    addons_path=addons_path,
                    module=value,
                    addons_man_files=addons_man_files,
                )
                keyword_line += (
                    f' <a href="{man_file_path}">{value.replace(".html", "")}</a>,'  # noqa: E501
                )
            keyword_line = keyword_line.rstrip(",")
            keyword_line += "</dd>"
            keyword_line += "\n"
            keywordsfile.write(keyword_line)
        keywordsfile.write("</dl>\n")
        # create toc
        toc = '<div class="toc">\n<h4 class="toc">Table of contents</h4><p class="toc">'  # noqa: E501
        test_length = 0
        char_list = create_char_list(keywords)
        all_keys = len(char_list.keys())
        for k in sorted(char_list.keys()):
            test_length += 1
            # toc += '<li><a href="#%s" class="toc">%s</a></li>' % (char_list[k], k)
            if test_length % 4 == 0 and test_length != all_keys:
                toc += '\n<a href="#%s" class="toc">%s</a>, ' % (char_list[k], k)
            elif test_length % 4 == 0 and test_length == all_keys:
                toc += '\n<a href="#%s" class="toc">%s</a>' % (char_list[k], k)
            elif test_length == all_keys:
                toc += '<a href="#%s" class="toc">%s</a>' % (char_list[k], k)
            else:
                toc += '<a href="#%s" class="toc">%s</a>, ' % (char_list[k], k)
        toc += "</p></div>\n"
        keywordsfile.write(toc)

        write_footer(keywordsfile, "index.html", year, template="html")


def main():
    args = sys.argv[1:]
    # The script used to take the format as an optional first argument.
    if args and args[0] == "md":
        sys.exit("The Markdown keyword page is generated by the documentation site")
    if args and args[0] == "html":
        args = args[1:]
    main_path = args[0] if args else None
    addons_path = args[1] if len(args) > 1 else None
    build_keywords(main_path=main_path, addons_path=addons_path)


if __name__ == "__main__":
    main()
