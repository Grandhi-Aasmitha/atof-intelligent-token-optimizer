package dev.atof;

import com.google.gson.JsonObject;
import java.util.ArrayList;

/** Fresh per-client candidate notices. Historical state is seeded, never replayed. */
final class ActivityNotifications {
    private ActivityNotifications(){}
    static String freshRequest(JsonObject activity,String cursor){
        if(activity==null||!activity.has("latest_outcome")||!activity.get("latest_outcome").isJsonObject())return "";
        JsonObject outcome=activity.getAsJsonObject("latest_outcome");
        if(!outcome.has("event")||!"candidate_returned".equals(outcome.get("event").getAsString()))return "";
        if(!outcome.has("request_id")||outcome.get("request_id").isJsonNull())return "";
        String id=outcome.get("request_id").getAsString();
        return id.matches("[A-Za-z0-9_-]{8,128}")&&!id.equals(cursor)?id:"";
    }
    static String describe(JsonObject activity){
        JsonObject c=activity!=null&&activity.has("latest_candidate")&&activity.get("latest_candidate").isJsonObject()
                ?activity.getAsJsonObject("latest_candidate"):new JsonObject();
        String before=count(c,"before_estimate"),after=count(c,"after_estimate"),saved=count(c,"saved_estimate");
        ArrayList<String> ids=new ArrayList<>();
        if(c.has("features")&&c.get("features").isJsonArray())for(var v:c.getAsJsonArray("features"))
            if(v.isJsonPrimitive()&&v.getAsString().matches("[A-Za-z0-9_.-]{1,100}"))ids.add(v.getAsString());
        String feature=ids.isEmpty()?"Feature details unavailable":String.join(", ",ids);
        String pct=count(c,"reduction_pct");
        return "Feature: "+feature+"\nOriginal estimate: "+before+" tokens\nOptimized estimate: "+after+
                " tokens\nEstimated tokens removed: "+saved+"\nEstimated reduction: "+pct+
                "\nFidelity: accepted by local candidate gate\nModel consumption: unverified; provider usage: unverified";
    }
    private static String count(JsonObject data,String key){
        try{var value=data.get(key);if(value==null||!value.isJsonPrimitive()||!value.getAsJsonPrimitive().isNumber())return "unavailable";
            double n=value.getAsDouble();if(!Double.isFinite(n)||n<0)return "unavailable";
            return key.equals("reduction_pct")?String.format(java.util.Locale.US,"%.1f%%",n):String.format(java.util.Locale.US,"%,.0f",n);
        }catch(Exception e){return "unavailable";}
    }
}
