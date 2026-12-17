const e = process.env;
const auth = encodeURIComponent(e.MONGO_INITDB_ROOT_USERNAME) + ':' + encodeURIComponent(e.MONGO_INITDB_ROOT_PASSWORD);
const members = ['mongo1:27017', 'mongo2:27017', 'mongo3:27017'];
const direct = new Mongo(`mongodb://${auth}@${members[0]}/admin?directConnection=true&serverSelectionTimeoutMS=15000`);
const admin = direct.getDB('admin');
try {
  const config = admin.runCommand({replSetGetConfig: 1});
  if (config.ok !== 1) { const error = new Error('Cannot read replica config'); error.code = config.code; throw error; }
  if (config.config._id !== 'linqo-rs' || JSON.stringify(config.config.members.map(m => m.host).sort()) !== JSON.stringify([...members].sort())) throw new Error('Unexpected existing replica config');
} catch (err) {
  if (err.code !== 94 && err.codeName !== 'NotYetInitialized') throw err;
  const result = admin.runCommand({
  replSetInitiate: {
    _id: 'linqo-rs',
    members: members.map((host, _id) => ({_id, host}))
  }
});

if (result.ok !== 1) {
  throw new Error('Replica set initialization failed');
}
}
const conn = new Mongo(`mongodb://${auth}@${members.join(',')}/admin?replicaSet=linqo-rs&serverSelectionTimeoutMS=15000&w=majority`);
const status = conn.getDB('admin').runCommand({replSetGetStatus:1});
if (status.members.filter(m=>m.state===1).length!==1 || status.members.filter(m=>m.state===2).length!==2) throw new Error('Waiting for all three data members');
const db = conn.getDB(e.MONGODB_DATABASE);
for (const [name,pwd] of [['linqo_api',e.MONGO_API_PASSWORD],['linqo_worker',e.MONGO_WORKER_PASSWORD]]) {
  const existing = db.getUser(name);
  if (!existing) db.createUser({user:name,pwd,roles:[{role:'readWrite',db:db.getName()}]}, {w:'majority',wtimeout:5000});
  else if (!existing.roles.some(r=>r.role==='readWrite' && r.db===db.getName())) throw new Error('Existing application role differs');
}
for (const name of ['links','link_totals','daily_counts','processed_clicks','report_jobs','api_probes','monitor_probes']) {
  if (!db.getCollectionNames().includes(name)) db.createCollection(name,{collation:{locale:'simple'},writeConcern:{w:'majority',wtimeout:5000}});
}
db.daily_counts.createIndex({code:1,date:1},{unique:true,collation:{locale:'simple'},writeConcern:{w:'majority',wtimeout:5000}});
// The monitoring user is optional: stacks without monitoring never pass its password.
if (e.MONGO_MONITOR_PASSWORD) {
  const wc = {w:'majority',wtimeout:5000};
  const probeRole = {
    privileges: [{resource:{db:db.getName(),collection:'monitor_probes'},actions:['find','insert','update']}],
    roles: []
  };
  if (!db.getRole('linqo_monitor_probe')) db.createRole({role:'linqo_monitor_probe',...probeRole}, wc);
  else db.updateRole('linqo_monitor_probe', probeRole, wc);
  const probeRoles = [{role:'linqo_monitor_probe',db:db.getName()}];
  const monitor = db.getUser('linqo_monitor');
  if (!monitor) db.createUser({user:'linqo_monitor',pwd:e.MONGO_MONITOR_PASSWORD,roles:probeRoles}, wc);
  else if (JSON.stringify(monitor.roles) !== JSON.stringify(probeRoles)) db.updateUser('linqo_monitor', {roles:probeRoles}, wc);
}
print('Replica topology and storage schema ready');
