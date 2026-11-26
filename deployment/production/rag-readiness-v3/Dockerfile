FROM vision-v054-readiness-v3:isolated
USER 0:0
COPY patch_session.py /tmp/patch-vision-readiness.py
RUN python /tmp/patch-vision-readiness.py && unlink /tmp/patch-vision-readiness.py
USER 10001:10001
