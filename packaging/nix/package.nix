{
  lib,
  stdenv,
  rustPlatform,
  installShellFiles,
  versionCheckHook,
  src,
  version ?
    (builtins.fromTOML (
      builtins.readFile "${src}/Cargo.toml"
    )).workspace.package.version,
  enableRar ? false,
}:
rustPlatform.buildRustPackage (finalAttrs: {
  pname = "zipagent";
  inherit src version;

  cargoLock.lockFile = "${src}/Cargo.lock";

  buildAndTestSubdir = "crates/cli";

  # The tests lower limits through environment variables that only debug
  # builds read.
  checkType = "debug";
  preBuild = ''
    unset ZSTD_SYS_USE_PKG_CONFIG
  '';
  preCheck = ''
    export HOME="$TMPDIR"
  '';

  nativeBuildInputs = [installShellFiles];

  # Enable RAR feature only if enableRar is selected
  buildFeatures = lib.optionals enableRar [
    "rar"
  ];

  # Upstream's own installers also put the short name `za` on PATH.
  postInstall =
    ''
      ln -s zipagent $out/bin/za
    ''
    + lib.optionalString (stdenv.buildPlatform.canExecute stdenv.hostPlatform) ''
      installShellCompletion --cmd zipagent \
        --bash <($out/bin/zipagent completions bash) \
        --fish <($out/bin/zipagent completions fish) \
        --zsh <($out/bin/zipagent completions zsh)
      $out/bin/zipagent man > zipagent.1
      installManPage zipagent.1
    ''
    + lib.optionalString enableRar ''
      install -Dm444 ${src}/LICENSE-UNRAR \
        $out/share/licenses/zipagent/LICENSE-UNRAR
    '';

  nativeInstallCheckInputs = [versionCheckHook];
  doInstallCheck = true;

  meta = {
    description = "Extract huge archives in place, needing free space only for the contents";
    homepage = "https://zipagent.dev";
    changelog = "https://github.com/Manan-Khanna05/zipagent/releases/tag/v${finalAttrs.version}";
    license = with lib.licenses;
      AND (
        [(OR [mit asl20])]
        ++ lib.optionals enableRar [unfreeRedistributable]
      );
    maintainers = [];
    mainProgram = "zipagent";
  };
})
