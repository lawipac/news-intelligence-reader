abi <abi/4.0>,
include <tunables/global>

profile reader-rootlesskit /opt/gitea-runner/bin/rootlesskit flags=(unconfined) {
  userns,
  include if exists <local/reader-rootlesskit>
}
