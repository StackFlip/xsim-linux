"""Owned, generated signing fixtures. Never reads or edits Apple images."""
import datetime as dt
import hashlib
import plistlib
import struct
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa,padding,ec
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID,ObjectIdentifier


def item(tag,data):
    size=len(data);width=(size.bit_length()+7)//8
    length=bytes([size])if size<128 else bytes([128|width])+size.to_bytes(width,'big')
    return bytes([tag])+length+data


def seq(*items):return item(48,b''.join(items))
def setof(*items):return item(49,b''.join(sorted(items)))
def number(value):
    data=value.to_bytes(max(1,(value.bit_length()+7)//8),'big')
    return item(2,b'\x00'+data if data[0]&128 else data)
def oid(text):
    values=list(map(int,text.split('.')));result=bytearray()
    for value in [values[0]*40+values[1],*values[2:]]:
        encoded=[value&127];value>>=7
        while value:encoded.insert(0,128|(value&127));value>>=7
        result.extend(encoded)
    return item(6,bytes(result))
def alg(name='2.16.840.1.101.3.4.2.1'):return seq(oid(name),item(5,b''))
def parts(raw):
    """Tiny independent fixture splitter, used only on generated DER."""
    result=[];at=0
    while at<len(raw):
        begin=at;size=raw[at+1];at+=2
        if size&128:
            count=size&127;size=int.from_bytes(raw[at:at+count],'big');at+=count
        result.append((raw[begin],raw[at:at+size],raw[begin:at+size]));at+=size
    return result


class Fixture:
    def __init__(self):
        self.keys=[rsa.generate_private_key(public_exponent=65537,key_size=2048)for _ in range(3)]
        self.names=[x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,name)])for name in ['Owned software fixture','Apple Code Signing Certification Authority','Owned test root']]
        self.chain=self.certificates()

    def certificates(self,marker=True,eku=True,critical=False,leaf_key=None,path_length=None,leaf_ca=False):
        keys=[leaf_key or self.keys[0],*self.keys[1:]];certs=[]
        for index in range(3):
            issuer=min(index+1,2);is_ca=index>0 or leaf_ca
            builder=x509.CertificateBuilder().subject_name(self.names[index]).issuer_name(self.names[issuer]).public_key(keys[index].public_key()).serial_number(100+index).not_valid_before(dt.datetime(2000,1,1)).not_valid_after(dt.datetime(2001,1,1))
            builder=builder.add_extension(x509.BasicConstraints(ca=is_ca,path_length=path_length if index==2 else None),critical=True)
            builder=builder.add_extension(x509.KeyUsage(digital_signature=index==0,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=is_ca,crl_sign=is_ca,encipher_only=False,decipher_only=False),critical=True)
            builder=builder.add_extension(x509.SubjectKeyIdentifier.from_public_key(keys[index].public_key()),critical=False)
            builder=builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(keys[issuer].public_key()),critical=False)
            if index<2:
                builder=builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CODE_SIGNING if eku or index else ExtendedKeyUsageOID.SERVER_AUTH]),critical=True)
            if index==0 and marker:builder=builder.add_extension(x509.UnrecognizedExtension(ObjectIdentifier('1.2.840.113635.100.6.22'),b'\x05\x00'),critical=False)
            if index==0 and critical:builder=builder.add_extension(x509.UnrecognizedExtension(ObjectIdentifier('1.2.3.4.5.6.7'),b'\x05\x00'),critical=True)
            certs.append(builder.sign(self.keys[issuer],hashes.SHA256()))
        return certs

    def resign(self,certificate,issuer_key,algorithm='1.2.840.113549.1.1.11',hash_algorithm=None,duplicate_extension=False):
        outer=parts(certificate.public_bytes(serialization.Encoding.DER))[0];fields=parts(outer[1]);tbs=parts(fields[0][1]);replacement=alg(algorithm);tbs[2]=(48,b'',replacement)
        if duplicate_extension:
            extension_index=next(i for i,value in enumerate(tbs)if value[0]==163)
            extensions=parts(tbs[extension_index][1])[0]
            first=parts(extensions[1])[0][2]
            tbs[extension_index]=(163,b'',item(163,item(48,extensions[1]+first)))
        body=seq(*(value[2]for value in tbs));signature=issuer_key.sign(body,padding.PKCS1v15(),hash_algorithm or hashes.SHA256())
        return x509.load_der_x509_certificate(seq(body,replacement,item(3,b'\x00'+signature)))

    def cms(self,cd,chain=None,agility1=None,agility2=None,duplicate_attribute=False,tamper_signature=False,ber_envelope=False,ber_attrs=False,ber_certset=False):
        chain=chain or self.chain;hashed=hashlib.sha256(cd).digest()
        values=[('1.2.840.113549.1.9.3',oid('1.2.840.113549.1.7.1')),('1.2.840.113549.1.9.4',item(4,hashed)),('1.2.840.113635.100.9.1',item(4,plistlib.dumps({'cdhashes':[agility1 if agility1 is not None else hashed[:20]]}))),('1.2.840.113635.100.9.2',seq(oid('2.16.840.1.101.3.4.2.1'),item(4,agility2 if agility2 is not None else hashed)))]
        attrs=[seq(oid(name),setof(value))for name,value in values]
        if duplicate_attribute:attrs.append(attrs[0])
        signed=setof(*attrs);signature=self.keys[0].sign(signed,padding.PKCS1v15(),hashes.SHA256())
        if tamper_signature:signature=bytes([signature[0]^1])+signature[1:]
        sid=seq(chain[0].issuer.public_bytes(),number(chain[0].serial_number))
        attributes=(b'\xa0\x80'+parts(signed)[0][1]+b'\0\0')if ber_attrs else item(160,parts(signed)[0][1])
        signer=seq(number(1),sid,alg(),attributes,alg('1.2.840.113549.1.1.11'),item(4,signature))
        certificates=sorted(c.public_bytes(serialization.Encoding.DER)for c in chain)
        content=seq(oid('1.2.840.113549.1.7.1'))
        if ber_envelope:content=b'\x30\x80'+oid('1.2.840.113549.1.7.1')+b'\0\0'
        certificate_set=b'\xa0\x80'+b''.join(certificates)+b'\0\0' if ber_certset else item(160,b''.join(certificates))
        body=number(1)+setof(alg())+content+certificate_set+setof(signer)
        if ber_envelope:return b'\x30\x80'+oid('1.2.840.113549.1.7.2')+b'\xa0\x80\x30\x80'+body+b'\0\0'*3
        return seq(oid('1.2.840.113549.1.7.2'),item(160,item(48,body)))

    def image(self,external=False,extra_slot=None,duplicate_slot=False,overlap=False,exec_size=None,chain=None,**cms_options):
        limit=8192;exec_size=exec_size or limit
        segment=struct.pack('<II16s4Q4I',0x19,72,b'__TEXT',0x100000000,max(12288,exec_size),0,exec_size,5,5,0,0)
        # Fixed signature reservation makes the signed load command independent of CMS length.
        reserve=16384;header=struct.pack('<8I',0xfeedfacf,0x1000007,3,2,2,88,0,0)
        code=header+segment+struct.pack('<4I',0x1d,16,limit,reserve)
        code+=bytes((index*17+11)%256 for index in range(limit-len(code)))
        special={2:struct.pack('>III',0xfade0c01,12,0),5:struct.pack('>II',0xfade7171,10)+b'{}',7:struct.pack('>II',0xfade7172,10)+b'\x30\x00'}
        ident=b'org.xsim.owned-signing-fixture\x00';ident+=b'\x00'*((-len(ident))%4)
        hashoff=88+len(ident)+7*32;length=hashoff+64
        cd=struct.pack('>9I4B4I4Q',0xfade0c02,length,0x20400,0,hashoff,88,7,2,limit,32,2,0,12,0,0,0,0,0,0,0,0)+ident
        cd+=b''.join(hashlib.sha256(special[slot]).digest()if slot in special else b'\x55'*32 if external and slot==1 else b'\x00'*32 for slot in range(7,0,-1))
        cd+=b''.join(hashlib.sha256(code[index:index+4096]).digest()for index in range(0,limit,4096))
        cms=self.cms(cd,chain=chain,**cms_options);blobs=[(0,cd),*special.items(),(65536,struct.pack('>II',0xfade0b01,8+len(cms))+cms)]
        if extra_slot is not None:blobs.append((extra_slot,cd))
        if duplicate_slot:blobs.append((0,cd))
        position=12+8*len(blobs);table=[];payload=b'';locations={}
        for slot,blob in blobs:
            locations[slot]=limit+position;table.append(struct.pack('>II',slot,position));payload+=blob;position+=len(blob)
        if overlap:table[1]=struct.pack('>II',2,12+8*len(blobs))
        signature=struct.pack('>III',0xfade0cc0,position,len(blobs))+b''.join(table)+payload
        image=code+signature+b'\x00'*(reserve-len(signature))
        return image,cd,cms,locations

    def crl(self,index,when,revoked=False,stale=False,delta=False):
        issuer=self.chain[index+1];key=self.keys[index+1]
        builder=x509.CertificateRevocationListBuilder().issuer_name(issuer.subject).last_update(when-dt.timedelta(hours=2)).next_update(when-dt.timedelta(hours=1)if stale else when+dt.timedelta(hours=1))
        builder=builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()),critical=False)
        if delta:builder=builder.add_extension(x509.DeltaCRLIndicator(1),critical=False)
        if revoked:
            entry=x509.RevokedCertificateBuilder().serial_number(self.chain[index].serial_number).revocation_date(when-dt.timedelta(days=1)).build()
            builder=builder.add_revoked_certificate(entry)
        return builder.sign(key,hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    def ocsp(self,index,when,revoked=False,single_critical=False):
        from cryptography.x509 import ocsp
        issuer=self.chain[index+1];key=self.keys[index+1]
        response=ocsp.OCSPResponseBuilder().add_response(cert=self.chain[index],issuer=issuer,algorithm=hashes.SHA1(),cert_status=ocsp.OCSPCertStatus.REVOKED if revoked else ocsp.OCSPCertStatus.GOOD,this_update=when-dt.timedelta(hours=1),next_update=when+dt.timedelta(hours=1),revocation_time=when-dt.timedelta(days=1)if revoked else None,revocation_reason=None).responder_id(ocsp.OCSPResponderEncoding.HASH,issuer).sign(key,hashes.SHA256())
        raw=response.public_bytes(serialization.Encoding.DER)
        if not single_critical:return raw
        outer=parts(parts(raw)[0][1]);wrapped=parts(outer[1][1])[0];response_bytes=parts(wrapped[1]);basic=parts(parts(response_bytes[1][1])[0][1]);tbs=parts(basic[0][1]);responses=parts(tbs[-1][1]);single=responses[0]
        extension=seq(oid('1.2.3.4.5.6.8'),item(1,b'\xff'),item(4,b'\x05\x00'))
        new_single=item(48,single[1]+item(161,seq(extension)));new_responses=seq(new_single)
        new_tbs=seq(*(value[2]for value in tbs[:-1]),new_responses)
        signature=key.sign(new_tbs,padding.PKCS1v15(),hashes.SHA256())
        new_basic=seq(new_tbs,basic[1][2],item(3,b'\x00'+signature))
        return seq(outer[0][2],item(160,seq(response_bytes[0][2],item(4,new_basic))))
