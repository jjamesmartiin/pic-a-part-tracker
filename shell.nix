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
    if [ -t 0 ]; then
      python menu.py
      exit
    fi
  '';
}
