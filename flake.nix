{
  description = "GRASS";

  nixConfig = {
    extra-substituters = [ "https://osgeo-grass.cachix.org" ];
    extra-trusted-public-keys = [ "osgeo-grass.cachix.org-1:gSGWYIC69ccAr9aP7vnvr5g5JG3l0zER3Z061vYbe50=" ];

    bash-prompt = "\\[\\033[1m\\][grass-dev]\\[\\033\[m\\]\\040\\w >\\040";
  };

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
  };

  outputs = inputs@{ flake-parts, ... }:
    flake-parts.lib.mkFlake { inherit inputs; } {

      systems = [ "x86_64-linux" ];

      perSystem = { config, self', inputs', pkgs, system, ... }: {

        packages.grass = pkgs.callPackage ./package.nix { };

        devShells.default = pkgs.mkShell {
          inputsFrom = [ self'.packages.grass ];

          # additional packages
          buildInputs = with pkgs.python3Packages; [
            pytest
          ];

          LOCALE_ARCHIVE = "${pkgs.glibcLocales}/lib/locale/locale-archive";

          shellHook = ''
            function dev-help {
              echo -e "\nWelcome to a GRASS development environment !"
              echo "Build GRASS using following commands:"
              echo
              echo " 1.  ./configure --prefix=\$(pwd)/app"
              echo " 2.  make -j$(nproc)"
              echo " 3.  make install"
              echo
              echo "After editing a module, rebuild just its directory and run it without reinstalling."
              echo "For example, from the repository root:"
              echo
              echo " 1.  make -C raster/r.info"
              echo " 2.  ./bin.\$(app/bin/grass --config arch)/grass --tmp-project XY --exec r.info --help"
              echo
              echo "Run tests:"
              echo
              echo " 1.  export PYTHONPATH=\$(app/bin/grass --config python_path):\$PYTHONPATH"
              echo " 2.  export LD_LIBRARY_PATH=\$(app/bin/grass --config path)/lib:\$LD_LIBRARY_PATH"
              echo " 3.  pytest"
              echo
              echo "Note: run 'nix flake update' from time to time to update dependencies."
              echo
              echo "Run 'dev-help' to see this message again."
            }

            dev-help
          '';
        };
      };

      flake = { };
    };
}
