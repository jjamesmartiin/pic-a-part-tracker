{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  name = "picapart-tracker";

  buildInputs = with pkgs; [
    (python3.withPackages (ps: with ps; [
      requests
      pytest
      pytest-mock
    ]))
  ];

  shellHook = ''
    echo "pic-a-part tracker dev environment"
    python menu.py
  '';
}
