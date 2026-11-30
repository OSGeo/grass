MODULE_TOPDIR = ../..

LIBES = $(RASTER3DLIB) $(RASTERLIB) $(GISLIB)
DEPENDENCIES = $(RASTER3DDEP) $(GISDEP) $(RASTERDEP)

PROGRAMS = r.colors r3.colors

r_colors_OBJS = raster_main.o edit_colors.o rules.o stats.o
r3_colors_OBJS = raster3d_main.o edit_colors.o rules.o stats.o

include $(MODULE_TOPDIR)/include/Make/Multi.make

default: multi thumbnails

# The thumbnails are rendered once into $(GUIDIR)/images, where the GUI
# reads them at runtime (the color table selection widget), and copied from
# there to the documentation trees.
thumbnails: $(BIN)/r.mapcalc$(EXE) $(BIN)/r.colors$(EXE) $(GUIDIR)/images/colortables $(HTMLDIR)/colortables $(MDDIR)/source/colortables
ifndef CROSS_COMPILING
	$(call run_grass, $(GRASS_HOME)/utils/thumbnails.py $(GUIDIR)/images/colortables)
	$(INSTALL_DATA) $(GUIDIR)/images/colortables/*.png $(HTMLDIR)/colortables
	$(INSTALL_DATA) $(GUIDIR)/images/colortables/*.png $(MDDIR)/source/colortables
endif

$(HTMLDIR)/colortables: $(HTMLDIR)
	$(MKDIR) $@

$(MDDIR)/source/colortables: $(MDDIR)
	$(MKDIR) $@

$(GUIDIR)/images/colortables:
	$(MKDIR) $@

.PHONY: thumbnails
