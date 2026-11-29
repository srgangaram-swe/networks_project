# Testbed safety

The experiment may need root to create network namespaces and configure Linux
traffic control. Development and ordinary CI must not require root.

Only use dedicated lab interfaces or project-owned namespaces. Setup must refuse
the host's default-route interface unless an explicit, reviewed testbed profile
proves it is isolated. Record ownership before changing state. Cleanup must
remove only resources created by the current run and tolerate interruption.
Never flush host-wide firewall or routing tables.

Native Wi-Fi collection is a separate read-only network adapter. It may use the
existing Wi-Fi management interface for explicitly authorized local traffic,
but it never changes that interface, the router, routes or firewall rules.
Both endpoint addresses must be usable private addresses on the same subnet.
SSH keeps strict host-key checks and noninteractive authentication. The helpers
run as the checkout owner, allow only the reviewed workload commands and hold
owned leases while children run. Cleanup waits for those children and refuses
another attempt's lease. The guide explains recovery after a lost connection.

Traffic must remain between authorized endpoints. Cap rate, runtime, child
process count, and output size. Do not use public targets or replay personal,
campus, employer, or production traffic. A borrowed machine needs its owner's
permission before configuration changes.

Credentials, private notes, and unreviewed captures stay local. Commit only small,
reviewed reference bundles containing synthetic traffic. Validate request IDs,
lengths, version fields, numeric finiteness, and file paths at each boundary.
Incomplete evidence must fail validation rather than produce a success plot.

CI uses hosted runners with read-only repository permissions. It does not
deploy or reconfigure hardware. Privileged tests run separately on an isolated
Linux testbed with recorded permission, configuration, and cleanup evidence.

The optional linux_namespaces input enables a separate manual job on a
disposable GitHub-hosted Ubuntu runner. Dispatch it only for a trusted source
revision. It has read-only repository access and no deployment credentials.
Its privileged commands create project-owned namespaces and leave host NICs,
routes, and firewall rules alone. Pull-request events cannot enable this job.

The separate nucbox_setup manual input runs the four unloaded namespace setup
checks on another disposable hosted Linux job. It has no hardware credentials,
does not deploy to the NucBox, and does not run the randomized loaded pilot.
Its source/configuration checks and ownership rules match the local setup path.
The hardware inspection command only reads local tool and sysfs evidence.
Default-route discovery is informational; no reported interface becomes
authorized for mutation, including when route discovery fails.

The NucBox installer is a separate, explicit --install action for Ubuntu 24.04.
It uses sudo only for distribution packages, then prepares the local Python
environment and runs checks as the calling account. It requires a non-root
caller and never launches a privileged experiment or modifies physical network
configuration. Its portable checks use local loopback traffic. It also builds
and checks the retained C++ prototype with sanitizer instrumentation.
The manual Linux campaign job tests this installation path on a disposable
host. Installing packages is not a vulnerability audit or device certification.

RPC uses the same bounded subprocesses and isolated endpoint validation as
the foreground workload. It has no authentication or encryption and must not
be exposed to public networks. The physical helpers allow only the reviewed
RPC script alongside the existing workloads. Neither RPC nor the loopback
mode grants permission to modify a management interface.
