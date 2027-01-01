# details of the scanner

Previously, scouting was done by paper and pen. A scouter would have a slip of paper with the data to collect, and then 

Goals are to:
- Digitlize scouting pipeline
  - Replace typing in entries by hand, as this can incur mistakes and cause issues in general
- Design a more robust version of ScoutingPASS's implementation that solely does not rely on any forms of keyboard 
  - this is done because their implementation relies on having a excel sheet open and a QR code scanner using keyboard mode, inputting said data
  - Structured interchange format instead of tsv
- Decentralize copies as much as possible
  - A laptop running the program should not have the central source of truth
    - Can be subjected to possible data manipulation and losses if laptop dies.
- Be able to have multiple centralized sources to be used
  - A "system" of adapters, plugging into various sources, such as Google Sheets, API calls, direct SQL database, etc
- Optimized and intended for offline and limited connectivity environments, such as venues with poor internet connectivity
  - While complying to R301 regulations
- Learn the lessons from BeakleVision
  - Do not provide scope creep by shoving all
