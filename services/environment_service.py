from copy import deepcopy


class EnvironmentService:

    ENVIRONMENTS = {
        "professional_studio": {
            "name": "Professional Podcast Studio",
            "background": "#101827",
            "floor": "#263244",
            "accent": "#38BDF8",
            "projector": "#F8FAFC",
            "host_style": "professional"
        },
        "kids_classroom": {
            "name": "3D Kids Classroom",
            "background": "#BAE6FD",
            "floor": "#FDE68A",
            "accent": "#F97316",
            "projector": "#FFFFFF",
            "host_style": "cartoon_3d"
        },
        "academic_classroom": {
            "name": "Academic Classroom",
            "background": "#1E293B",
            "floor": "#475569",
            "accent": "#22C55E",
            "projector": "#F8FAFC",
            "host_style": "academic"
        },
        "technology_studio": {
            "name": "Technology Studio",
            "background": "#0F172A",
            "floor": "#1E293B",
            "accent": "#06B6D4",
            "projector": "#E0F2FE",
            "host_style": "professional"
        },
        "corporate_studio": {
            "name": "Corporate Presentation Studio",
            "background": "#E2E8F0",
            "floor": "#64748B",
            "accent": "#2563EB",
            "projector": "#FFFFFF",
            "host_style": "corporate"
        },
        "research_studio": {
            "name": "Research Studio",
            "background": "#172554",
            "floor": "#334155",
            "accent": "#818CF8",
            "projector": "#EEF2FF",
            "host_style": "professional"
        }
    }

    @classmethod
    def configure(cls, analysis):

        environment = analysis["environment"]

        if environment not in cls.ENVIRONMENTS:
            raise ValueError("Unsupported environment")

        config = deepcopy(
            cls.ENVIRONMENTS[environment]
        )

        config.update({
            "environment": environment,
            "topic": analysis["topic"],
            "visual_style": analysis["visual_style"],
            "resolution": {
                "width": 1280,
                "height": 720
            },
            "fps": 25,
            "projector_config": {
                "enabled": True,
                "dynamic": True,
                "title": analysis["projector_title"],
                "key_concepts": analysis["key_concepts"],
                "visual_objects": analysis["visual_objects"],
                "position": {
                    "x": 330,
                    "y": 60,
                    "width": 620,
                    "height": 400
                }
            }
        })

        return config
