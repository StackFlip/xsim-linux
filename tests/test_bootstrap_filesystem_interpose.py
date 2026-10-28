"""Qualify the actual wrapper/public/private route with ordinary signals and fault."""
from tests import test_bootstrap_filesystem_route_observer as previous
from tools.observe_bootstrap_filesystem_route import interpose_config

class Interposed(previous.RouteTests):
    interposed=True
    @property
    def config(self):return interpose_config(super().config,'/synthetic-counter','unused',0)
    def route_path(self,buffered):
        s=self.config['stages']
        initial=['preparation_prepare_return','resource_return','volume_producer','preparation_table']
        sequence=[('preparation_table',None),('route_wrapper',None),('route_public',None),('route_dispatch',None),('route_private','route_convert' if buffered else None)]
        if buffered:
            for _ in range(45):sequence += [(k,None) for k in ('route_convert','route_load','route_store','route_stored')]
        sequence += [('route_private_return',None),('route_wrapper_return',None),('preparation_table_return',None)]
        peak,_=self.simulate(s,sequence,initial);self.assertEqual(peak,4)
