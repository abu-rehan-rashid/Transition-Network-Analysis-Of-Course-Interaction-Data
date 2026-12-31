# How a course log becomes a network

## Follow one request

1. The local launcher binds to loopback port 5055. The Flask factory prepares a short-lived session key and temporary run store.
2. The upload controller accepts one file. The ingestion and validation services parse the selected worksheet or UTF-8 CSV, check scope, and report rejected rows.
3. The preprocessing and sequence services pseudonymize students and order each student's retained events by UTC timestamp with stable source-order ties. The pipeline keeps student boundaries intact.
4. Network and metrics services count adjacent ordered pairs. A repeated activity contributes a self-loop. An isolated single event contributes a node. Pathway counts include overlapping triples.
5. The clustering service standardizes eight student features and fits three exploratory groups when the profiles permit it. Session boundaries affect session features only.
6. The analysis and export controllers use the same run results for the dashboard, report and downloads. The browser loads Plotly locally.

## Check the demo by hand

The 18 nonempty sequences contain 738 events. Each sequence has one fewer transition than events, yielding 720 transitions. The graph has 14 nodes and 20 directed edges including one self-loop. Excluding that loop gives a density of 19 / (14 × 13), approximately 0.1044.

## Operational boundary

Keep the server on the local machine. Use a dedicated storage directory and one server process. The run store removes abandoned run folders at startup and attempts cleanup at normal exit. Clear Run removes the current analysis. Downloaded files remain under the user's control. Never point the temporary root at a shared project or data archive.

## Developer checks

Run the suite from the repository root. The tests cover validation, sequences, graph metrics, cluster inputs, temporary storage, web routes, exports, demo totals and packaging exclusions. For new source files, review and update the explicit list in scripts/share-files.txt before distributing a new build.
