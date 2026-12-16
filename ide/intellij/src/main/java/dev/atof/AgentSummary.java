package dev.atof;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonElement;

/** Conservative summary of locally registered clients and historical MCP discovery. */
final class AgentSummary {
    private AgentSummary(){}
    static String render(JsonObject status){return render(status,null);}
    static String render(JsonObject status,JsonObject capabilities){
        JsonArray clients=status!=null&&status.has("clients")&&status.get("clients").isJsonArray()?status.getAsJsonArray("clients"):new JsonArray();
        JsonArray activity=status!=null&&status.has("activity")&&status.get("activity").isJsonArray()?status.getAsJsonArray("activity"):new JsonArray();
        StringBuilder out=new StringBuilder("Agents: ");
        String[] agents={"copilot","codex","claude"};
        for(int i=0;i<agents.length;i++){
            if(i>0)out.append(" | ");String agent=agents[i];int count=0;java.util.HashSet<String> ids=new java.util.HashSet<>();
            for(var value:clients)if(value.isJsonObject()){
                JsonObject client=value.getAsJsonObject();
                if(client.has("agent")&&agent.equals(client.get("agent").getAsString())){count++;if(client.has("id"))ids.add(client.get("id").getAsString());}
            }
            boolean discovered=false,invoked=false;
            for(var value:activity)if(value.isJsonObject()){
                JsonObject event=value.getAsJsonObject();
                if(event.has("event")&&"tools_list".equals(event.get("event").getAsString())&&event.has("client_id")&&ids.contains(event.get("client_id").getAsString()))discovered=true;
                if(event.has("event")&&"tools_call".equals(event.get("event").getAsString())&&event.has("client_id")&&ids.contains(event.get("client_id").getAsString()))invoked=true;
            }
            out.append(agent).append(": ").append(count==0?availability(agent,capabilities):count+" registered");
            if(count>0)out.append(discovered?"; discovery observed":"; discovery not observed").append(invoked?"; invocation observed":"; invocation not observed");
        }
        return out.toString();
    }
    private static String availability(String agent,JsonObject capabilities){
        if(capabilities==null||!capabilities.has(agent)||!capabilities.get(agent).isJsonObject())return "not registered; host availability unknown";
        JsonObject capability=capabilities.getAsJsonObject(agent);
        if(!capability.has("surfaces")||!capability.get("surfaces").isJsonArray())return "not registered; host availability unknown";
        boolean available=false,detected=false;
        for(JsonElement value:capability.getAsJsonArray("surfaces"))if(value.isJsonObject()&&value.getAsJsonObject().has("installed_host")){
            String state=value.getAsJsonObject().get("installed_host").getAsString();
            available|="available".equals(state);detected|="not_detected".equals(state);
        }
        return "not registered; "+(available?"available, setup required":detected?"not installed or CLI not detected":"host availability unknown");
    }
}
