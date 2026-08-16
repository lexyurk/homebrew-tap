class GarminCli < Formula
  desc "Fast, ergonomic command-line client for Garmin Connect"
  homepage "https://github.com/lexyurk/garmin-cli"
  version "0.1.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_darwin_arm64.tar.gz"
      sha256 "b98854fab876b73350ea39665ffa4c02f8059fd7d110a1d0cd992430fc03b28c"
    else
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_darwin_amd64.tar.gz"
      sha256 "9ba648cd9db8d91fa50018c5f1a1d0a210c313ee68a10f081f98e2f0a003a184"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_linux_arm64.tar.gz"
      sha256 "e756684cdfc7ee148543d2f275373d3256cea13593dbc072e2b815b84b22bee3"
    else
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_linux_amd64.tar.gz"
      sha256 "dfd8afa83bd2c7af901d201a66b463d9e92cb09db7594205f707f1458160f5b6"
    end
  end

  def install
    bin.install "garmin"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/garmin version")
  end
end
