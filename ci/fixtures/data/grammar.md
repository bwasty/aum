# AUM grammar (test fixture)

Version: 9.9.1
Status: fixture

An invented grammar: four top-level forms, one per label kind.

```lisp
(aum
 (name "Fixture Grammar")

 (BLINK                                     ;his  the owner's form
  (b BLINK)
  (blink lowercase-twin))

 (zephyr                                    ;mine  an agent's proposal
  (gust "zephyr wind"))

 (lantern                                   ; no label
  (light lantern))

 (harbor (dock ship)))                      ;local  a local form
```
