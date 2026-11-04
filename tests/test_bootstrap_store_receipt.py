"""Exact-width memory reads and generated-store byte/inode persistence receipts."""
import hashlib
import errno
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from tools import bootstrap_store_receipt as receipt


class StoreReceiptTests(unittest.TestCase):
    def reader(self, data, base=0x1000):
        def read(address, size):
            if address < base or address+size > base+len(data): raise OSError('unmapped')
            return data[address-base:address-base+size]
        return read

    def test_actual_1040_bytes_and_int_results_are_kept_without_padding_assumptions(self):
        data = struct.pack('<IiII',16,0x400,0xdeadbeef,0x10203040)+b'/actual/store\0'
        data = data.ljust(1040,b'\xcc')+struct.pack('<i',45)+b'\xde\xad\xbe\xef'
        read = self.reader(data)
        value = receipt.access_request(read,0x1000,1040,0x1410,1000)
        self.assertEqual(value['size'],1040); self.assertEqual(len(bytes.fromhex(value['bytes'])),1040)
        self.assertEqual(value['count'],1); self.assertEqual(value['entries'][0]['path'],'/actual/store')
        self.assertEqual(value['entries'][0]['flags'],0x400)
        self.assertEqual(value['results_before']['values'],[45])
        self.assertEqual(value['results_before']['bytes'],'2d000000')
        self.assertEqual(value['uid_argument'],1000)

    def test_multiple_descriptors_out_of_order_strings_and_zero_offset_reuse(self):
        data = b''.join(struct.pack('<IiII',o,f,0,0) for o,f in [(52,1),(0,2),(48,4)])+b'/b\0\0/a\0'
        value = receipt.decode_access(data)
        self.assertEqual(value['count'],3)
        self.assertEqual([e['path'] for e in value['entries']],['/a','/a','/b'])
        read = self.reader(struct.pack('<3i',0,45,-78))
        self.assertEqual(receipt.results(read,0x1000,3)['values'],[0,45,-78])
        read = self.reader(struct.pack('<3i',0,0,0))
        self.assertEqual(receipt.results(read,0x1000,3)['values'],[0,0,0])

    def test_truncated_bad_extents_paths_and_unmapped_reads_refuse(self):
        for data in (b'',bytes(1040),struct.pack('<4I',4096,0,0,0)+b'/a\0',
                     struct.pack('<4I',16,0,0,0)+b'ab'):
            with self.subTest(size=len(data)), self.assertRaises(ValueError): receipt.decode_access(data)
        for size in (0,-1,16385):
            with self.assertRaises(ValueError): receipt.exact(lambda a,n:b'',1,size)
        with self.assertRaises(ValueError): receipt.exact(lambda a,n:b'',1,4)
        with self.assertRaises(OSError): receipt.uint32(self.reader(b''),0x1000)
        with self.assertRaises(ValueError): receipt.results(self.reader(b''),0x1000,101)
        with self.assertRaises(ValueError): receipt.cstring(lambda a,n:b'x',0x1000,8)

    def test_group_errors_zero_and_oversized_counts_never_read_group_memory(self):
        frame = 0x2000; calls = []
        def read(a,n):
            calls.append((a,n))
            if a == frame-0x58: return struct.pack('<I',1000)
            if a == frame-0x4c: return struct.pack('<I',20)
            raise AssertionError('uninitialized group memory read')
        for count in (-45,0,17):
            calls.clear(); value = receipt.credential_result(read,frame,count)
            self.assertEqual(value['count'],count); self.assertIsNone(value['groups'])
            self.assertEqual(calls,[(frame-0x58,4),(frame-0x4c,4)])
            self.assertEqual(value['uid'],1000); self.assertEqual(value['gid'],20)

    def test_group_one_and_sixteen_use_exact_uint32_extents(self):
        frame=0x2000
        for count in (1,16):
            calls=[]
            def read(a,n):
                calls.append((a,n))
                if a==frame-0x58: return struct.pack('<I',0xffffffff)
                if a==frame-0x4c: return struct.pack('<I',0xfffffffe)
                self.assertEqual((a,n),(frame-0xd0,count*4))
                return struct.pack('<'+'I'*count,*range(count))
            value=receipt.credential_result(read,frame,count)
            self.assertEqual(value['groups'],list(range(count)))
            self.assertEqual(value['uid'],0xffffffff); self.assertEqual(value['gid'],0xfffffffe)
            self.assertEqual(calls[-1][1],count*4)

    def test_exact_signed_widths_and_credentials_are_read_only(self):
        self.assertEqual(receipt.signed(0x12345678ffffffff,32),-1)
        self.assertEqual(receipt.signed(0xffffffffffffffd3),-45)
        data=bytearray(0x200)
        before=bytes(data); receipt.credential_result(self.reader(data,0x1f00),0x2000,-45)
        self.assertEqual(bytes(data),before)

    def test_stable_full_bytes_inode_transition_and_failed_replacement_gate(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            root=Path(tmp); temporary=root/'temporary'; destination=root/'destination'
            data=b'generated database\x00'*100000
            temporary.write_bytes(data); destination.write_bytes(b'old')
            before=receipt.file_receipt(temporary,[root],retain=root/'retained')
            self.assertTrue(before['stable']); self.assertEqual(before['sha256'],hashlib.sha256(data).hexdigest())
            temporary.replace(destination)
            swapped=receipt.file_receipt(destination,[root]); written=receipt.file_receipt(destination,[root])
            unloaded=receipt.file_receipt(destination,[root])
            flags=dict(flags=2,rename=0,replacement=1,write=1,seeded=True,clean_unload=True)
            self.assertTrue(receipt.persistence(before,swapped,written,unloaded,**flags)['passes'])
            for key,value in [('rename',-1),('replacement',0),('write',0),('seeded',False),('clean_unload',False),('flags',0)]:
                with self.subTest(key=key):
                    self.assertFalse(receipt.persistence(before,swapped,written,unloaded,**dict(flags,**{key:value}))['passes'])
            other=root/'same-bytes-different-inode';other.write_bytes(data)
            other_receipt=receipt.file_receipt(other,[root])
            self.assertEqual(other_receipt['sha256'],unloaded['sha256'])
            self.assertNotEqual(other_receipt['before']['inode'],unloaded['before']['inode'])
            verdict=receipt.persistence(before,swapped,written,other_receipt,**flags)
            self.assertTrue(verdict['byte_equal']);self.assertFalse(verdict['inode_equal']);self.assertFalse(verdict['passes'])
            unloaded=dict(unloaded,sha256='0'*64)
            self.assertFalse(receipt.persistence(before,swapped,written,unloaded,**flags)['passes'])

    def test_real_retained_copy_is_immutable_and_large_cache_only(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            root=Path(tmp); source=root/'generated'; source.write_bytes(b'authored test data')
            value=receipt.file_receipt(source,[root],retain=root/'retained')
            self.assertTrue(value['available']); retained=Path(value['retained'])
            self.assertEqual(retained.read_bytes(),source.read_bytes()); self.assertFalse(retained.stat().st_mode & 0o222)
            self.assertFalse(receipt.file_receipt(source,[root],retain='/tmp/outside-store-evidence')['available'])

    def test_missing_racing_and_nonregular_files_are_not_stable_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'generated'
            self.assertFalse(receipt.file_receipt(source,[root])['available'])
            source.write_bytes(b'one'); actual=os.fstat; count=0
            def racing(fd):
                nonlocal count
                count+=1
                if count==2: source.write_bytes(b'changed')
                return actual(fd)
            with patch.object(receipt.os,'fstat',racing):
                value=receipt.file_receipt(source,[root])
            self.assertFalse(value['available']); self.assertFalse(value['stable'])
            fifo=root/'fifo'; os.mkfifo(fifo)
            self.assertFalse(receipt.file_receipt(fifo,[root])['available'])

    def test_namespace_alias_requires_inode_proof_and_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); data=root/'data'; data.mkdir(); (data/'file').write_bytes(b'data')
            alias=root/'alias'; alias.symlink_to(data,target_is_directory=True)
            self.assertTrue(receipt.file_receipt(alias/'file',[data],aliases=[(alias,data)])['available'])
            alias.unlink(); alias.mkdir()
            self.assertFalse(receipt.file_receipt(alias/'file',[data],aliases=[(alias,data)])['available'])
            outside=root/'outside'; outside.write_bytes(b'no')
            (data/'escape').symlink_to(outside)
            self.assertFalse(receipt.file_receipt(data/'escape',[data])['available'])
            (data/'dir').symlink_to(root,target_is_directory=True)
            self.assertFalse(receipt.file_receipt(data/'dir/outside',[data])['available'])
            for path in (outside, data/'../outside', Path('relative')):
                self.assertFalse(receipt.file_receipt(path,[data])['available'])

    def test_header_requires_valid_nonnull_192_byte_source_not_zero_fill(self):
        data=bytearray(512); read=self.reader(data)
        good=receipt.header_result(read,0x1000,192,0x1100,1)
        self.assertTrue(good['passes']); self.assertEqual(len(bytes.fromhex(good['copied_bytes'])),192)
        for source,size in ((0,192),(0x1000,191),(0x1000,0)):
            self.assertFalse(receipt.header_result(read,source,size,0x1100,1)['passes'])
        data[0x128]=2
        self.assertFalse(receipt.header_result(read,0x1000,192,0x1100,1)['passes'])

    def test_actual_expansion_proves_only_exact_alias_and_owned_sibling(self):
        request=dict(count=1,entries=[dict(path='/Volumes/SystemRoot/owned/data/store')])
        value=receipt.store_paths(request,'/owned/data/store','/Volumes/SystemRoot/owned/data/temp',
                                  '/Volumes/SystemRoot/owned/data/store',['/owned/data'])
        self.assertEqual(value['temporary_path'],'/owned/data/temp')
        self.assertEqual(value['destination_path'],'/owned/data/store')
        reverse=receipt.store_paths(request,'/owned/data/store','/owned/data/store','/owned/data/temp',['/owned/data'])
        self.assertEqual(reverse['temporary_path'],'/owned/data/temp')
        for expanded,left,right in [('/elsewhere/store','/owned/data/temp','/owned/data/store'),
                                     ('/owned/data/store','/owned/escape/temp','/owned/data/store'),
                                     ('/owned/data/store','/owned/data/a','/owned/data/b')]:
            with self.assertRaises(ValueError): receipt.store_paths(request,expanded,left,right,['/owned/data'])
        request['entries'][0]['path']='/fake-SystemRoot/owned/data/store'
        with self.assertRaises(ValueError): receipt.store_paths(request,'/owned/data/store','/owned/data/temp','/owned/data/store',['/owned/data'])

    def test_renamed_parent_is_a_racing_path_even_when_open_inode_is_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); parent=root/'parent'; parent.mkdir(); source=parent/'generated';source.write_bytes(b'one')
            original=os.fstat; calls=0
            def racing(fd):
                nonlocal calls
                calls+=1
                if calls==2:
                    parent.rename(root/'moved');parent.mkdir();(parent/'generated').write_bytes(b'other')
                return original(fd)
            with patch.object(receipt.os,'fstat',racing): value=receipt.file_receipt(source,[root])
            self.assertFalse(value['available']);self.assertFalse(value['stable'])

    def test_namespace_owner_must_survive_the_entire_file_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'generated';source.write_bytes(b'synthetic data')
            settings=dict(server=dict(pid=123,start='456',sha256='0'*64),roots=[str(root)])
            with patch.object(receipt,'process_identity',side_effect=[Path('/'),ValueError('namespace owner changed')]):
                value=receipt.server_file_receipt(source,settings)
            self.assertFalse(value['available']);self.assertIn('namespace owner changed',value['error'])
            self.assertEqual(value['server'],settings['server'])


class AuthorizationWitnessTests(unittest.TestCase):
    def policy(self, entries=None):
        row = dict(state='checked-absent', errno=errno.ENODATA)
        if entries is not None:
            row = dict(state='present', bytes=(struct.pack('<I', 2)+b''.join(
                struct.pack('<HHI', *e) for e in entries)).hex())
        return dict(state='observed', raw={'system.posix_acl_access': row}, darwin=dict(state='unknown'))

    def decision(self, mode, uid=1000, owner=0, gid=1000, group=0, policy=None, membership=None):
        return receipt.posix_decision(dict(mode=0o100000|mode, uid=owner, gid=group),
            self.policy() if policy is None else policy, uid, gid, 2, membership)

    def test_owner_grant_deny_and_nonowner_equal_group_world_bits(self):
        for mode, expected in ((0o600, 'allow'), (0o066, 'deny')):
            self.assertEqual(self.decision(mode, owner=1000)['verdict'], expected)
        for mode, expected in ((0o622, 'allow'), (0o600, 'deny')):
            value = self.decision(mode)
            self.assertEqual(value['verdict'], expected); self.assertEqual(value['unresolved_gids'], [])

    def test_actual_root_root_0660_preserves_gid_zero_question_and_exclusion(self):
        value = self.decision(0o660)
        self.assertEqual(value['verdict'], 'unknown'); self.assertEqual(value['unresolved_gids'], [0])
        self.assertEqual(self.decision(0o660, membership={0: False})['verdict'], 'deny')
        self.assertEqual(self.decision(0o660, membership={0: True})['verdict'], 'allow')
        # Exclusion groups: being a member can deny a right the world has.
        self.assertEqual(self.decision(0o606)['verdict'], 'unknown')
        self.assertEqual(self.decision(0o606, membership={0: True})['verdict'], 'deny')
        self.assertEqual(self.decision(0o606, membership={0: False})['verdict'], 'allow')
        self.assertEqual(self.decision(0o660, gid=0)['verdict'], 'allow')
        self.assertEqual(self.decision(0o666, uid=0)['verdict'], 'unknown')

    def test_linux_acl_named_user_mask_groups_and_invalid_policy_are_separate_from_darwin(self):
        undefined = 0xffffffff
        entries = [(1,6,undefined),(2,2,1000),(4,0,undefined),(8,2,20),(16,2,undefined),(32,0,undefined)]
        self.assertEqual(self.decision(0o620, policy=self.policy(entries))['verdict'], 'allow')
        entries[4] = (16,0,undefined)
        self.assertEqual(self.decision(0o600, policy=self.policy(entries))['verdict'], 'deny')
        self.assertEqual(self.decision(0o660, policy=self.policy(entries))['verdict'], 'unknown')
        entries = [(1,6,undefined),(4,0,undefined),(8,2,20),(16,2,undefined),(32,0,undefined)]
        value = self.decision(0o620, policy=self.policy(entries))
        self.assertEqual(value['verdict'], 'unknown'); self.assertEqual(value['unresolved_gids'], [0,20])
        self.assertEqual(self.decision(0o620, policy=self.policy(entries), membership={20:True})['verdict'], 'allow')
        for data in (b'', struct.pack('<I', 3)+b'\0'*24, bytes.fromhex(self.policy(entries)['raw']['system.posix_acl_access']['bytes'])+b'bad'):
            with self.assertRaises(ValueError): receipt.posix_acl(data)
        for bad in (entries[::-1], entries+[(32,0,undefined)], [(1,6,undefined),(2,2,1000),(4,0,undefined),(32,0,undefined)]):
            with self.assertRaises(ValueError): receipt.posix_acl(bytes.fromhex(self.policy(bad)['raw']['system.posix_acl_access']['bytes']))

    def test_acl_absence_is_checked_and_unreadable_unsupported_darwin_or_unknown_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            fd = os.open(tmp, os.O_PATH)
            try:
                missing = OSError(errno.ENODATA, 'no ACL')
                with patch.object(receipt.os, 'listxattr', return_value=[]), patch.object(receipt.os, 'getxattr', side_effect=missing):
                    value = receipt.metadata_acl(fd)
                self.assertEqual(value['state'], 'observed')
                self.assertEqual(value['raw']['system.posix_acl_access']['state'], 'checked-absent')
                self.assertEqual(value['darwin']['state'], 'unknown')
                for error in (OSError(errno.EOPNOTSUPP,'unsupported'), OSError(errno.EACCES,'unreadable')):
                    with patch.object(receipt.os, 'listxattr', return_value=[]), patch.object(receipt.os, 'getxattr', side_effect=error):
                        value = receipt.metadata_acl(fd)
                    self.assertEqual(value['state'], 'unknown')
                    self.assertEqual(self.decision(0o666, policy=value)['verdict'], 'unknown')
                for name in ('user.com.apple.system.Security', 'system.nfs4_acl', 'security.selinux'):
                    with patch.object(receipt.os, 'listxattr', return_value=[name]), patch.object(receipt.os, 'getxattr', return_value=b'deny/allow opaque'):
                        value = receipt.metadata_acl(fd)
                    self.assertEqual(value['state'], 'unknown'); self.assertIn(name, value['raw'])
                with patch.object(receipt.os, 'listxattr', return_value=[]), patch.object(receipt.os, 'getxattr', return_value=b'bad ACL'):
                    self.assertEqual(receipt.metadata_acl(fd)['state'], 'unknown')
            finally: os.close(fd)
        self.assertEqual(self.decision(0o666, policy={})['verdict'], 'unknown')

    def context(self, root):
        raw = Path('/proc/self/stat').read_text(); start = raw[raw.rindex(')')+2:].split()[19]
        taskraw = Path('/proc/self/task',str(os.getpid()),'stat').read_text()
        caller = dict(pid=os.getpid(), start=start, tid=os.getpid(), thread_start=taskraw[taskraw.rindex(')')+2:].split()[19])
        server = dict(pid=os.getpid(), start=start, sha256=hashlib.sha256(Path('/proc/self/exe').read_bytes()).hexdigest())
        return caller, dict(server=server, roots=[str(root)])

    def witness(self, root, path=None, credentials=None):
        path = root/'directory/data' if path is None else path
        caller, settings = self.context(root)
        request = dict(count=1,entries=[dict(path='/Volumes/SystemRoot'+str(path),flags=0x400)],uid_argument=1000)
        credentials = credentials or dict(uid=1000,gid=1000,count=-45,groups=None,state='typed-error')
        return receipt.authorization_witness(request, str(path), credentials, settings, caller)

    def test_metadata_only_includes_all_ancestors_mounts_acl_and_keeps_unknown_groups(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            root=Path(tmp); (root/'directory').mkdir(); path=root/'directory/data'; path.write_bytes(b'secret store bytes')
            before=path.stat()
            # The only opens of generated data use O_PATH; there is no root-open permission shortcut.
            actual=os.open
            def metadata_open(name, flags, *args, **kw):
                if name == 'data': self.assertTrue(flags & os.O_PATH)
                return actual(name,flags,*args,**kw)
            with patch.object(receipt.os,'open',metadata_open): value=self.witness(root)
            self.assertEqual(value['state'],'observed',value)
            self.assertTrue(value['stable']); self.assertTrue(value['metadata_only'])
            self.assertIsNone(value['credentials']['groups']); self.assertEqual(value['decision']['verdict'],'unknown')
            self.assertEqual(value['components'][0]['path'],'/')
            leaf=value['components'][-1]
            self.assertEqual(leaf['stat']['inode'],before.st_ino);self.assertEqual(leaf['stat']['uid'],before.st_uid)
            self.assertEqual(leaf['type'],0o100000);self.assertIn('root',leaf['mount']);self.assertIn('flags',leaf['mount'])
            self.assertEqual(path.stat(),before)
            self.assertNotIn('secret',str(value));self.assertNotIn('sha256',leaf)

    def test_symlink_namespace_missing_nonregular_and_path_alias_refusals(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            root=Path(tmp);(root/'directory').mkdir();(root/'directory/data').write_bytes(b'data')
            (root/'alias').symlink_to(root/'directory',target_is_directory=True)
            value=self.witness(root,root/'alias/data')
            self.assertEqual(value['state'],'unknown');self.assertIn('symlink',value['error'])
            self.assertEqual(value['components'][-1]['symlink'],str(root/'directory'))
            for path in (root/'missing', root/'directory', root/'../outside'):
                self.assertEqual(self.witness(root,path)['state'],'unknown')
            self.assertTrue(self.witness(root,root/'missing')['components'])
            caller, settings=self.context(root)
            bad=dict(count=1,entries=[dict(path='/fake-alias/data',flags=0x400)])
            self.assertEqual(receipt.authorization_witness(bad,str(root/'directory/data'),{},settings,caller)['state'],'unknown')
            readlink=os.readlink
            def mismatch(path,*a,**kw):
                return 'mnt:[999999999]' if str(path)=='/proc/%d/ns/mnt'%os.getpid() else readlink(path,*a,**kw)
            with patch.object(receipt.os,'readlink',mismatch): value=self.witness(root)
            self.assertEqual(value['state'],'unknown');self.assertIn('namespace mismatch',value['error'])
            caller['thread_start']='0'
            with self.assertRaisesRegex(ValueError,'birth changed'):receipt.namespace_facts(caller,settings['server'])

    def test_renamed_chmod_and_mount_races_remain_unknown(self):
        for change in ('rename','chmod','mount'):
            with self.subTest(change=change), tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
                root=Path(tmp);directory=root/'directory';directory.mkdir();(directory/'data').write_bytes(b'data')
                chain=receipt.metadata_chain; calls=0
                def racing(*a,**kw):
                    nonlocal calls
                    result=chain(*a,**kw);calls+=1
                    if calls==1:
                        if change=='rename':
                            directory.rename(root/'old');directory.mkdir();(directory/'data').write_bytes(b'different')
                        elif change=='chmod':directory.chmod(0o700)
                    return result
                table=receipt.mount_table; tables=0
                def mount_race(proc):
                    nonlocal tables
                    value=table(proc);tables+=1
                    if change=='mount' and tables==2:value['sha256']='changed'
                    return value
                with patch.object(receipt,'metadata_chain',racing),patch.object(receipt,'mount_table',mount_race):value=self.witness(root)
                self.assertEqual(value['state'],'unknown',value);self.assertFalse(value['stable']);self.assertIn('raced',value['error'])

    def test_readonly_and_opaque_mounts_are_distinct_from_guest_authority(self):
        for kind in ('ro','opaque','idmapped'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
                root=Path(tmp);(root/'directory').mkdir();(root/'directory/data').write_bytes(b'data')
                component=receipt.metadata_component
                def mount_policy(fd,path,mounts):
                    row=component(fd,path,mounts)
                    if path==str(root/'directory/data'):
                        row['mount']=dict(row['mount'],device_matches_stat=True,filesystem='ext4')
                        if kind=='ro':row['mount']['flags']=['ro']
                        if kind=='opaque':row['mount']['filesystem']='nfs4'
                        if kind=='idmapped':row['mount']['optional']=['idmapped']
                    return row
                with patch.object(receipt,'metadata_component',mount_policy):value=self.witness(root)
                self.assertEqual(value['state'],'observed',value)
                self.assertEqual(value['components'][-1]['linux_posix']['verdict'],'deny' if kind=='ro' else 'unknown')
                self.assertEqual(value['decision']['verdict'],'unknown')

    def test_acl_and_birth_races_cannot_become_policy_evidence(self):
        for kind in ('acl','birth'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
                root=Path(tmp);(root/'directory').mkdir();(root/'directory/data').write_bytes(b'data')
                component=receipt.metadata_component;namespace=receipt.namespace_facts;leaves=0;namespaces=0
                def acl_race(fd,path,mounts):
                    nonlocal leaves
                    row=component(fd,path,mounts)
                    if path==str(root/'directory/data'):
                        leaves+=1
                        if kind=='acl' and leaves>1:row['acl']=dict(state='unknown',reason='ACL changed')
                    return row
                def birth_race(*args):
                    nonlocal namespaces
                    namespaces+=1
                    if kind=='birth' and namespaces>1:raise ValueError('caller PID/thread birth changed')
                    return namespace(*args)
                with patch.object(receipt,'metadata_component',acl_race),patch.object(receipt,'namespace_facts',birth_race):value=self.witness(root)
                self.assertEqual(value['state'],'unknown');self.assertFalse(value['stable'])
                self.assertEqual(value['decision']['verdict'],'unknown')

    def test_opaque_mount_does_not_erase_the_separate_gid_zero_membership_question(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            root=Path(tmp);(root/'directory').mkdir();(root/'directory/data').write_bytes(b'data')
            component=receipt.metadata_component
            def root_0660(fd,path,mounts):
                row=component(fd,path,mounts)
                if path==str(root/'directory/data'):
                    row['stat']=dict(row['stat'],mode=0o100660,uid=0,gid=0)
                    row['acl']=self.policy()
                    row['mount']=dict(row['mount'],device_matches_stat=False)
                return row
            for groups in (None,[1000]):
                credentials=dict(uid=1000,gid=1000,count=-45 if groups is None else 1,groups=groups,
                                 state='typed-error' if groups is None else 'observed')
                with patch.object(receipt,'metadata_component',root_0660):value=self.witness(root,credentials=credentials)
                leaf=value['components'][-1]
                self.assertEqual(leaf['posix_dac']['unresolved_gids'],[0])
                self.assertEqual(value['linux_posix']['unresolved_gids'],[0])
                self.assertEqual(value['decision']['verdict'],'unknown')
                self.assertEqual(value['credentials'],credentials)


if __name__=='__main__': unittest.main()
