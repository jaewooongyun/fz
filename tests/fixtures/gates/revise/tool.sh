#!/bin/bash
grep -c ok revise/one.sh || echo missing-line
echo judged-by-outside-tool
