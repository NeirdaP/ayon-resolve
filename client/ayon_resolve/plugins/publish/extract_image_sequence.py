import os
import pyblish.api
import ayon_resolve.api
from ayon_core.pipeline import publish


class ExtractImageSequence(publish.Extractor):
    label = "Extract Image Sequence"
    order = pyblish.api.ExtractorOrder + 0.1
    families = ["plate"]
    hosts = ["resolve"]

    def process(self, instance):
        self.log.info("Starting image sequence export...")

        project_manager = ayon_resolve.api.bmdvr.GetProjectManager()
        project = project_manager.GetCurrentProject()
        timeline = project.GetCurrentTimeline()
        if not project or not timeline:
            raise RuntimeError("No active Resolve project or timeline found")


        # Make sure we have a valid staging dir
        staging_dir = instance.data.get("stagingDir")

        if not staging_dir:
            staging_dir = os.path.join(
                self.data["workspaceDir"],
                instance.data["subset"],
                "image_sequence"
            )
            os.makedirs(staging_dir, exist_ok=True)
            instance.data["stagingDir"] = staging_dir

        image_dir = os.path.join(staging_dir, "image_sequence")
        os.makedirs(image_dir, exist_ok=True)

        file_format = "exr"
        codecs = project.GetRenderCodecs(file_format)
        self.log.info(f"Available codecs : {codecs}")
        codec = "RGBFloat"
        project.SetCurrentRenderFormatAndCodec(file_format, codec)
        self.log.info(f"Rendering to {image_dir}")

        project.DeleteAllRenderJobs()

        render_settings = {
            "TargetDir": image_dir, 
            "MarkIn": instance.data.get("sourceStart"),
            "MarkOut": instance.data.get("sourceEnd")
        }
        project.SetRenderSettings(render_settings)

        job_id = project.AddRenderJob()
        self.log.info(f"Job id: {job_id}")
        if not job_id:
            raise RuntimeError("Failed to create Resolve render job")

        project.StartRendering([job_id])

        # Wait until render completes
        while project.IsRenderingInProgress():
            self.log.debug("…rendering frames…")
        self.log.info("Image sequence render complete")

        # Gather only filenames (no full paths)
        filenames = sorted(
            f for f in os.listdir(image_dir)
            if f.lower().endswith((".dpx", ".exr", ".tiff", ".jpg", ".j2c"))
        )

        if not filenames:
            raise RuntimeError(f"No frames found in {image_dir}")

        representations = instance.data.setdefault("representations", [])
        representations.append({
            "name": "frames",
            "ext": "exr",
            "stagingDir": image_dir,
            "files": filenames
        })


        instance.data["representations"] = representations

        self.log.info(f"Registered {len(filenames)} frames at {image_dir}")
