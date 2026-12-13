import json
import subprocess
import sys
from pathlib import Path
import unittest

class Routing(unittest.TestCase):
    def test_services(self):
        cmd = [sys.executable, str(Path(__file__).with_name("render.py")), "backend", "frontend"]
        items = json.loads(subprocess.check_output(cmd))["items"]
        self.assertEqual(len(items), 4)
        for dep, svc, scope in [(items[0], items[1], "ClusterIP"), (items[2], items[3], "LoadBalancer")]:
            self.assertEqual(svc["spec"]["type"], scope)
            template = dep["spec"]["template"]
            self.assertEqual(template["metadata"]["labels"], svc["spec"]["selector"])
            container = template["spec"]["containers"][0]
            self.assertEqual(container["ports"][0]["containerPort"], svc["spec"]["ports"][0]["targetPort"])
        self.assertEqual(container["env"][0]["value"], "http://api:8080/api/search")

if __name__ == "__main__":
    unittest.main()
