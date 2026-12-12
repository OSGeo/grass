/*!
 * \file kdtree.h
 *
 * \brief Dynamic balanced k-d tree implementation
 *
 * k-d tree is a multidimensional (k-dimensional) binary search tree for
 * nearest neighbor search and is part of \ref btree2.
 *
 * Copyright and license:
 *
 * SPDX-FileCopyrightText: 2014 GRASS Development Team
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * \author Markus Metz
 *
 * \par References
 * Bentley, J. L. (1975). "Multidimensional binary search trees used for
 * associative searching". Communications of the ACM 18 (9): 509.
 * doi:10.1145/361002.361007
 *
 * \par Features
 * - This k-d tree is a dynamic tree:
 *   elements can be inserted and removed any time.
 * - This k-d tree is balanced:
 *   subtrees have a similar depth (the difference in subtrees' depths is
 *   not allowed to be larger than the balancing tolerance).
 *
 * Here is a structure of basic usage:
 *
 * Create a new k-d tree:
 *
 *     kdtree_create(...);
 *
 * Insert points into the tree:
 *
 *     kdtree_insert(...);
 *
 * Alternatively create a new k-d tree from an array of points, which is much
 * faster than inserting the points one by one:
 *
 *     kdtree_create_from_points(...);
 *
 * Optionally optimize the tree:
 *
 *     kdtree_optimize(...);
 *
 * Search k nearest neighbors:
 *
 *     kdtree_knn(...);
 *
 * Search all neighbors in radius:
 *
 *     kdtree_dnn(...);
 *
 * Destroy the tree:
 *
 *     kdtree_destroy(...);
 *
 * \todo
 * Doxygen ignores comment for last parameter after `);`.
 * The parameter description now goes to the end of function description.
 *
 * \todo
 * Include formatting to function descriptions.
 */

/*!
 * \brief Node for k-d tree
 */
struct kdnode {
    unsigned char dim;     /*!< split dimension of this node */
    unsigned char depth;   /*!< depth at this node */
    unsigned char balance; /*!< flag to indicate if balancing is needed */
    double *c;             /*!< coordinates */
    int uid;               /*!< unique id of this node */
    struct kdnode
        *child[2]; /*!< link to children: `[0]` for smaller, `[1]` for larger */
};

/*!
 * \brief k-d tree
 */
struct kdtree {
    unsigned char ndims;    /*!< number of dimensions */
    unsigned char *nextdim; /*!< split dimension of child nodes */
    int csize;              /*!< size of coordinates in bytes */
    int btol;               /*!< balancing tolerance */
    size_t count;           /*!< number of items in the tree */
    struct kdnode *root;    /*!< tree root */
    struct kdnode
        *nodes;    /*!< nodes of a tree built by kdtree_create_from_points(),
                        NULL for a tree built by inserting items */
    double *pool;  /*!< coordinates of a tree built by
                        kdtree_create_from_points(), NULL for a tree built by
                        inserting items */
    size_t nnodes; /*!< number of nodes in the nodes array */
};

/*!
 * \brief k-d tree traversal
 */
struct kdtrav {
    struct kdtree *tree;      /*!< tree being traversed */
    struct kdnode *curr_node; /*!< current node */
    struct kdnode *up[256];   /*!< stack of parent nodes */
    int top;                  /*!< index for stack */
    int first;                /*!< little helper flag */
};

/*! create a new k-d tree */
struct kdtree *kdtree_create(char ndims, /*!< number of dimensions */
                             int *btol   /*!< optional balancing tolerance */
);

/*! destroy a tree */
void kdtree_destroy(struct kdtree *t);

/*! clear a tree, removing all entries */
void kdtree_clear(struct kdtree *t);

/*! insert an item (coordinates c and uid) into the k-d tree
 *
 * The uid must be truly unique: no two points in the tree may share a uid,
 * independently of their coordinates. The uid is the caller's handle. It is
 * returned with query results by kdtree_knn(), kdtree_dnn(), kdtree_rnn() and
 * kdtree_traverse(), and the caller resolves it through its own side table to
 * fetch additional information about the point. The library cannot verify uid
 * uniqueness, so this is the caller's responsibility. Inserting a point with
 * a uid which is already in the tree is not detected and can make the
 * caller's uid-to-data mapping ambiguous.
 *
 * The uid is the tie breaker in the ordering used by the searches and the
 * build. Its value therefore affects the shape of the tree, but it does not
 * affect the correctness of the distances returned by the searches. The order
 * of results, and the selection of a candidate when more than the requested
 * number of neighbors are at the same distance, can depend on the uid values.
 *
 * Do not use INT_MIN (0x80000000) as a uid. kdtree_knn(), kdtree_dnn() and
 * kdtree_rnn() use it as the query point's own identity when no skip uid is
 * given, so a point with this uid would be invisible to those searches. Uids
 * are int values and the usable addressable space is 2^31 - 1 points.
 *
 * Points rejected as duplicates are not added to the tree and never appear in
 * query results.
 */
int kdtree_insert(struct kdtree *t, /*!< k-d tree */
                  double *c,        /*!< coordinates */
                  int uid,          /*!< the point's unique id */
                  bool dc           /*!< allow duplicate coordinates */
);

/*! create a new k-d tree from an array of points
 *
 * The tree is built in O(n log n) time by splitting the points at their
 * median, so it is perfectly balanced and does not need to be optimized
 * afterwards. Compared to inserting the points one by one, this is much
 * faster and needs less memory.
 *
 * Points with identical coordinates are handled like kdtree_insert() does:
 * with dc = false only the first point of a set of points with identical
 * coordinates is added to the tree, with dc = true only the first point of
 * a set of points with identical coordinates and identical uid is added.
 * With unique uids, dc = true can therefore reject only repeated entries
 * in the raw input array which have both identical coordinates and an
 * identical uid. Identical coordinates with different uids remain distinct
 * points.
 *
 * The uid must be truly unique: no two points in the tree may share a uid,
 * independently of their coordinates. The uid is the caller's handle. It is
 * returned with query results by kdtree_knn(), kdtree_dnn(), kdtree_rnn() and
 * kdtree_traverse(), and the caller resolves it through its own side table to
 * fetch additional information about the point. The library cannot verify uid
 * uniqueness, so this is the caller's responsibility.
 *
 * The uid is the tie breaker in the ordering used by the searches and the
 * build. Its value therefore affects the shape of the tree, but it does not
 * affect the correctness of the distances returned by the searches. The order
 * of results, and the selection of a candidate when more than the requested
 * number of neighbors are at the same distance, can depend on the uid values.
 *
 * Do not use INT_MIN (0x80000000) as a uid. kdtree_knn(), kdtree_dnn() and
 * kdtree_rnn() use it as the query point's own identity when no skip uid is
 * given, so a point with this uid would be invisible to those searches. Uids
 * are int values and the usable addressable space is 2^31 - 1 points.
 *
 * The uids of points rejected as duplicates are absent from query results. The
 * uids array is modified in place: on return it contains the uids of the
 * points which are in the tree, in the order of the input array. The remaining
 * entries of the uids array are undefined. The compacted array therefore lets
 * the caller identify the points which are in the tree.
 *
 * The nodes of the tree are stored in one contiguous array in the nodes
 * array, one node per point, in the order of the uids array. The coordinates
 * of the points are stored in one contiguous array in the pool, ndims values
 * per point, in the same order.
 */
struct kdtree *
kdtree_create_from_points(char ndims,           /*!< number of dimensions */
                          const double *coords, /*!< coordinates */
                          int *uids,            /*!< unique ids of the points */
                          int n,                /*!< number of points */
                          bool dc /*!< allow duplicate coordinates */
);

/*! remove an item from the k-d tree
 * coordinates c and uid must match */
int kdtree_remove(struct kdtree *t, /*!< k-d tree */
                  double *c,        /*!< coordinates */
                  int uid           /*!< the point's unique id */
);

/*! find k nearest neighbors
 * results are stored in uid (uids) and d (squared distances)
 * optionally an uid to be skipped can be given
 * useful when searching for the nearest neighbors of an item
 * that is also in the tree */
int kdtree_knn(struct kdtree *t, /*!< k-d tree */
               double *c,        /*!< coordinates */
               int *uid,         /*!< unique ids of the neighbors */
               double *d,        /*!< squared distances to the neighbors */
               int k,            /*!< number of neighbors to find */
               int *skip         /*!< unique id to skip */
);

/*! find all nearest neighbors within distance aka radius search
 * results are stored in puid (uids) and pd (squared distances)
 * memory is allocated as needed, the calling fn must free the memory
 * optionally an uid to be skipped can be given */
int kdtree_dnn(
    struct kdtree *t, /*!< k-d tree */
    double *c,        /*!< coordinates */
    int **puid,       /*!< unique ids of the neighbors */
    double **pd,      /*!< squared distances to the neighbors */
    double maxdist,   /*!< radius to search around the given coordinates */
    int *skip         /*!< unique id to skip */
);

/*! find all nearest neighbors within range aka box search
 * the range is specified with min and max for each dimension as
 * (min1, min2, ..., minn, max1, max2, ..., maxn)
 * results are stored in puid (uids) and pd (squared distances)
 * memory is allocated as needed, the calling fn must free the memory
 * optionally an uid to be skipped can be given */
int kdtree_rnn(struct kdtree *t, /*!< k-d tree */
               double *c,        /*!< coordinates for range */
               int **puid,       /*!< unique ids of the neighbors */
               int *skip         /*!< unique id to skip */
);

/*! k-d tree optimization, only useful if the tree will be heavily used
 * (more searches than items in the tree)
 * level 0 = a bit, 1 = more, 2 = a lot */
void kdtree_optimize(struct kdtree *t, /*!< k-d tree */
                     int level         /*!< optimization level */
);

/*! initialize tree traversal
 * (re-)sets trav structure
 * returns 0
 */
int kdtree_init_trav(struct kdtrav *trav, struct kdtree *tree);

/*! traverse the tree
 * useful to get all items in the tree non-recursively
 * struct kdtrav *trav needs to be initialized first
 * returns 1, 0 when finished
 */
int kdtree_traverse(struct kdtrav *trav, double *c, int *uid);
