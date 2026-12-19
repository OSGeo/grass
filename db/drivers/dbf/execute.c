/*****************************************************************************
 *
 * MODULE:       DBF driver
 *
 * AUTHOR(S):    Radim Blazek
 *
 * PURPOSE:      Simple driver for reading and writing dbf files
 *
 * SPDX-FileCopyrightText: 2000 GRASS Development Team
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 *****************************************************************************/
#include <stdbool.h>
#include <string.h>

#include <grass/dbmi.h>
#include <grass/gis.h>
#include <grass/glocale.h>

#include "globals.h"
#include "proto.h"

/* DBF has no transactions, but tools start and end one around their
 * statements regardless of the driver. Statements which only start or end
 * a transaction are accepted and do nothing, so the statements between
 * them run one by one as they would without a transaction. ROLLBACK is
 * not accepted because the changes cannot be undone. The SQL parser is not
 * extended instead because that would make these words reserved, and
 * columns named, e.g., end could no longer be used. */
static bool is_transaction_statement(const char *sql)
{
    static const char *statements[] = {
        "BEGIN", "BEGIN TRANSACTION", "COMMIT", "COMMIT TRANSACTION",
        "END",   "END TRANSACTION",
    };
    char *statement = G_store(sql);
    size_t length;
    bool found = false;

    G_squeeze(statement);
    length = strlen(statement);
    if (length > 0 && statement[length - 1] == ';') {
        statement[length - 1] = '\0';
        G_squeeze(statement);
    }
    for (size_t i = 0; i < sizeof(statements) / sizeof(statements[0]); i++) {
        if (G_strcasecmp(statement, statements[i]) == 0) {
            found = true;
            break;
        }
    }
    G_free(statement);

    return found;
}

int db__driver_execute_immediate(dbString *sql)
{
    char *s;
    int ret;

    s = db_get_string(sql);

    if (is_transaction_statement(s))
        return DB_OK;

    ret = execute(s, NULL);

    if (ret == DB_FAILED) {
        db_d_append_error(_("Unable to execute statement."));
        db_d_report_error();
        return DB_FAILED;
    }

    return DB_OK;
}
