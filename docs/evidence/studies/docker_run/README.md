# docker_run: the Docker image end to end

Backs "the Docker image ran the whole pipeline on the 400 train PDFs on one cloud A100 and scored
0.9999 in 19 minutes". Read [report.txt](report.txt) first.

- [score.txt](score.txt): [submission.csv](submission.csv), the job's output on the 400 train
  invoices, scored with the organisers' scorer: 0.9999 (extraction 0.9999, classification 1.0000).
- [job.log](job.log): the image's `docker_predict.sh` output, cold caches. `ocr_seconds=675`,
  `second_ocr_seconds=222`, `apertus_seconds=173`. [hf_job.log](hf_job.log) is the same run as HF
  Jobs logged it, with the download and upload steps around it.
- `local_build.log`, `space_build.log`: the image builds, local and in the private Space.

The job ran the image from a private Docker Space; the PDFs and outputs went through a private
dataset. Launcher: [scripts/docker_run/launch.sh](../../scripts/docker_run/launch.sh).
