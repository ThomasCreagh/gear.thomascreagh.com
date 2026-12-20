{
  description = "FastAPI dev shell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      pkgs = import nixpkgs {
        system = "x86_64-linux";
      };

      python = pkgs.python312;

      pythonEnv = python.withPackages (ps: with ps; [
        fastapi
        uvicorn
        sqlalchemy
        psycopg2
        pyjwt
        cryptography
        passlib
        bcrypt
        pydantic
        email-validator
        python-dotenv
        python-multipart
        openpyxl
        pandas
        apscheduler
        pillow
      ]);
    in
    {
      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [
          pythonEnv
        ];
      };

      # `nix flake check` runs the backend and frontend tests inside Nix's
      # build sandbox (no network, no home directory).
      checks.x86_64-linux.tests = pkgs.runCommand "gear-tests" {
        nativeBuildInputs = [ pythonEnv pkgs.nodejs ];
      } ''
        cp -r ${self} src
        chmod -R u+w src
        cd src
        python -m unittest discover -s backend/tests -v
        node --test frontend/tests/loans.test.cjs
        touch $out
      '';
    };
}
