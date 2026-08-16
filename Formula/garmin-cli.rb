class GarminCli < Formula
  desc "Fast, ergonomic command-line client for Garmin Connect"
  homepage "https://github.com/lexyurk/garmin-cli"
  version "0.1.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_darwin_arm64.tar.gz"
      sha256 "e4e4715f29624051de6f810f7da1676fe4d3ef8db22f648218ec4959451e040c"
    else
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_darwin_amd64.tar.gz"
      sha256 "7dc3e0a63268f11375af88de7e4e89e188fc30756b8ae40185b06926586ac242"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_linux_arm64.tar.gz"
      sha256 "79bb31c2d5a185aa2d5067b692e4230e9e95a23174917db86e1a417bb933a2f3"
    else
      url "https://github.com/lexyurk/garmin-cli/releases/download/v0.1.0/garmin-cli_0.1.0_linux_amd64.tar.gz"
      sha256 "a86a4e4f4957411a682688bd5fe4bd16fd8de82792b922a10ce0f7265207391f"
    end
  end

  def install
    bin.install "garmin"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/garmin version")
  end
end
